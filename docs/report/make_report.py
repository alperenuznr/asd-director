"""Write report.tex from results/ami_results.json and compile it (pdflatex, twice).

    python docs/report/make_report.py [results.json]
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
RES = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "results" / "ami_results.json"
R = json.loads(RES.read_text())
S = list(R.values())


def mean(xs):
    return float(np.mean(list(xs)))


def ap(key, s=None):
    return (s["models"][key]["mean_ap"] if s else mean(x["models"][key]["mean_ap"] for x in S))


def drow(s, src, m):
    return next(d for d in s["directors"] if d["source"] == src and d["method"] == m)


def dm(src, m, f):
    return mean(drow(s, src, m)[f] for s in S)


def pc(x, d=1):
    return f"{100 * x:.{d}f}"


V = {}
HAS_MICS = all("mics" in x["models"] for x in S)
MS = "fused" if HAS_MICS else "faces"
PEOPLE = ["A", "B", "C", "D"]


def pap(key, p):
    return mean(x["models"][key][p]["ap"] for x in S)


def tol(t, m):
    return mean(next(r for r in x["cut_tolerance"] if r["tolerance"] == t)[m] for x in S)


V["N"] = str(len(S))
V["N_WORD"] = {1: "one meeting", 2: "two meetings", 3: "three meetings"}.get(len(S), f"{len(S)} meetings")
V["MIN"] = f"{sum(s['minutes'] for s in S):.0f}"
V["FRAMES"] = f"{sum(s['minutes'] for s in S) * 60 * 25 * 4 / 1000:.0f}k"
V["MEETINGS"] = ", ".join(s["session"] for s in S)
V["AP_LR"] = pc(ap("lr_asd_talkset"))
V["AP_LIGHT"] = pc(ap("light_asd_talkset"))
main_spk = [p for p in PEOPLE if mean(x["speech_share"][p] for x in S) >= 0.05]
V["AP_LR_MAIN"] = pc(mean(x["models"]["lr_asd_talkset"][p]["ap"] for x in S for p in PEOPLE if x["speech_share"][p] >= 0.05))
V["AP_LIGHT_MAIN"] = pc(mean(x["models"]["light_asd_talkset"][p]["ap"] for x in S for p in PEOPLE if x["speech_share"][p] >= 0.05))
main_pairs = [(x, p) for x in S for p in PEOPLE if x["speech_share"][p] >= 0.05]
wx, wp = min(main_pairs, key=lambda xp: xp[0]["models"]["lr_asd_talkset"][xp[1]]["ap"])
V["WORST_P"], V["WORST_S"] = wp, wx["session"]
V["WORST_FACE"] = pc(wx["models"]["lr_asd_talkset"][wp]["ap"])
V["WORST_FUSED"] = pc(wx["models"]["lr_asd_talkset+mics"][wp]["ap"]) if HAS_MICS else ""
V["WORST_MICS"] = pc(wx["models"]["mics"][wp]["ap"]) if HAS_MICS else ""
V["FACE_HI"] = pc(max(x["models"]["lr_asd_talkset"][p]["ap"] for x, p in main_pairs))
V["N_FRONTAL90"] = str(sum(x["models"]["lr_asd_talkset"][p]["ap"] >= 0.9 for x, p in main_pairs))
V["N_MAIN"] = str(len(main_pairs))
if HAS_MICS:
    wins = sum(x["models"]["lr_asd_talkset+mics"][p]["ap"] > max(x["models"]["lr_asd_talkset"][p]["ap"], x["models"]["mics"][p]["ap"])
               for x in S for p in PEOPLE)
    V["FUSION_WINS"], V["N_PART"] = str(wins), str(len(S) * len(PEOPLE))
rare = [(x, p) for x in S for p in PEOPLE if x["speech_share"][p] < 0.05]
V["RARE"] = ("; ".join(f"{p} in {x['session']} speaks in only {pc(x['speech_share'][p])}\\,\\% of the frames" for x, p in rare)
             + ", too little for a stable AP. ") if rare else ""
V["RARE"] = V["RARE"][:1].upper() + V["RARE"][1:]
V["AP_LR_LO"] = pc(min(pap("lr_asd_talkset", p) for p in main_spk), 0)
V["AP_LR_HI"] = pc(max(pap("lr_asd_talkset", p) for p in main_spk), 0)
V["AGREE"] = pc(dm(MS, "rules", "agreement"))
V["AGREE_ARGMAX"] = pc(dm(MS, "argmax", "agreement"))
V["AGREE_VIT"] = pc(dm(MS, "viterbi", "agreement"))
V["F1"] = f"{dm(MS, 'rules', 'cut_f1'):.2f}"
V["F1_1S"] = f"{tol(1.0, 'rules'):.2f}"
V["CPM"] = f"{dm(MS, 'rules', 'cuts_per_min'):.1f}"
V["CPM_ARGMAX"] = f"{dm(MS, 'argmax', 'cuts_per_min'):.0f}"
V["CPM_VIT"] = f"{dm(MS, 'viterbi', 'cuts_per_min'):.1f}"
V["CPM_REF"] = f"{mean(s['reference']['cuts_per_min'] for s in S):.1f}"
V["CLOSE"] = pc(dm(MS, "rules", "speaker_closeup"))
V["CLOSE_VIT"] = pc(dm(MS, "viterbi", "speaker_closeup"))
V["CLOSE_REF"] = pc(mean(s["reference"]["speaker_closeup"] for s in S))
V["OVERLAP"] = pc(mean(s["overlap_share"] for s in S))
V["MEAN_NOTE"] = ", mean over the meetings" if len(S) > 1 else ""
V["EVIDENCE"] = "faces and headsets" if HAS_MICS else "faces"
V["AUDIO_DESC"] = ("the four headsets; their sum is the master audio." if HAS_MICS else
                   "one headset (participant B) as the only audio track: it picks up all four speakers, so the ASD "
                   "network hears the whole table, but its level alone cannot tell who speaks (the AMI server limited "
                   "downloads during the project, so the other headsets were not used).")

# generic values for the discussion text: @@AG_<source>_<method>@@, @@CPM_..@@, @@F1_..@@, @@CL_..@@, @@AP_<model>_<person>@@
for d in S[0]["directors"]:
    k = f"{d['source']}_{d['method']}"
    V[f"AG_{k}"] = pc(dm(d["source"], d["method"], "agreement"))
    V[f"CPM_{k}"] = f"{dm(d['source'], d['method'], 'cuts_per_min'):.1f}"
    V[f"F1_{k}"] = f"{dm(d['source'], d['method'], 'cut_f1'):.2f}"
    V[f"CL_{k}"] = pc(dm(d["source"], d["method"], "speaker_closeup"))
for key in S[0]["models"]:
    kk = key.replace("+", "_")
    V[f"AP_{kk}"] = pc(ap(key))
    for p in PEOPLE:
        V[f"AP_{kk}_{p}"] = pc(pap(key, p))
for p in PEOPLE:
    V[f"SHARE_{p}"] = pc(mean(x["speech_share"][p] for x in S))
if "visual_weight" in S[0]["sweeps"]:
    vw = [(r["value"], mean(x["sweeps"]["visual_weight"][i]["agreement"] for x in S), mean(x["sweeps"]["visual_weight"][i]["mean_ap"] for x in S))
          for i, r in enumerate(S[0]["sweeps"]["visual_weight"])]
    b = max(vw, key=lambda r: r[1])
    V["VW_BEST"], V["VW_BEST_AGREE"] = f"{b[0]:g}", pc(b[1])
    b = max(vw, key=lambda r: r[2])
    V["VW_BEST_AP"], V["VW_BEST_APV"] = f"{b[0]:g}", pc(b[2])
    V["VW_SENT"] = ("the default face weight of 0.6 in the fusion is also the best one" if V["VW_BEST"] == "0.6" else
                    f"a face weight of {V['VW_BEST']} in the fusion raises the rule director's agreement to {V['VW_BEST_AGREE']}\\,\\%")
mt = sweep_rows = [(r["value"], mean(x["sweeps"]["min_turn_sec"][i]["agreement"] for x in S)) for i, r in enumerate(S[0]["sweeps"]["min_turn_sec"])]
b = max(mt, key=lambda r: r[1])
V["MT_BEST"], V["MT_BEST_AGREE"] = f"{b[0]:g}", pc(b[1])

# ---- table 1: ASD average precision (per person for one meeting, per meeting otherwise)
models = [("Light-ASD", "light_asd_talkset", "1.0\\,M"), ("LR-ASD", "lr_asd_talkset", "0.84\\,M")]
if HAS_MICS:
    models = [("Headsets only", "mics", "--")] + models + [("LR-ASD + headsets", "lr_asd_talkset+mics", "0.84\\,M")]
if len(S) == 1:
    s0 = S[0]
    cols = [f"{p}$\\,$({s0['roles'].get(p, '')})" for p in PEOPLE]
    getv = [lambda key, p=p: pap(key, p) for p in PEOPLE]
else:
    cols = [x["session"] for x in S]
    getv = [lambda key, x=x: ap(key, x) for x in S]
rows = []
for label, key, params in models:
    vals = [pc(g(key)) for g in getv] + [pc(ap(key))]
    rows.append(f"{label} & {params} & " + " & ".join(vals) + r" \\")
V["T1_CAP"] = " per participant (role)" if len(S) == 1 else " per meeting, mean over its four participants"
V["T1_COLS"] = "l c " + " ".join("c" for _ in cols) + " c"
V["T1_HEAD"] = "Network & Params & " + " & ".join(cols) + r" & Mean \\"
V["T1_ROWS"] = "\n".join(rows)
V["SPEECH_SHARES"] = (", ".join(f"{p}\\,{pc(mean(x['speech_share'][p] for x in S))}\\,\\%" for p in PEOPLE) if len(S) == 1 else
                      f"between {pc(min(x['speech_share'][p] for x in S for p in PEOPLE))} and "
                      f"{pc(max(x['speech_share'][p] for x in S for p in PEOPLE))}\\,\\%")

# ---- table 2: directors against the reference cut
src_label = "Faces + headsets" if HAS_MICS else "Faces"
dirs = [("Loudest headset per frame" if HAS_MICS else "Max score per frame", "mics" if HAS_MICS else MS, "argmax"), (f"{src_label}, rules", MS, "rules"), (f"{src_label}, Viterbi", MS, "viterbi")]
if HAS_MICS:
    dirs += [("Headsets, rules", "mics", "rules"), ("Faces, rules", "faces", "rules")]
dirs += [("Always room view", "none", "always_wide")]
rows = []
for label, src, m in dirs:
    cells = [pc(dm(src, m, "agreement")), f"{dm(src, m, 'cut_precision'):.2f}", f"{dm(src, m, 'cut_recall'):.2f}",
             f"{dm(src, m, 'cut_f1'):.2f}", f"{dm(src, m, 'cuts_per_min'):.1f}", pc(dm(src, m, "speaker_closeup"))]
    if (src, m) == (MS, "rules"):
        cells = [f"\\textbf{{{c}}}" for c in cells]
    rows.append(f"{label} & " + " & ".join(cells) + r" \\")
rows.append(r"\midrule")
rows.append(f"Reference (true speech) & 100.0 & 1.00 & 1.00 & 1.00 & {V['CPM_REF']} & {V['CLOSE_REF']}" + r" \\")
V["T2_ROWS"] = "\n".join(rows)

# ---- sweep figure (main evidence), mean over meetings
def sweep(name):
    vals = [r["value"] for r in S[0]["sweeps"][name]]
    return [(v, mean(x["sweeps"][name][i]["agreement"] for x in S), mean(x["sweeps"][name][i]["cuts_per_min"] for x in S))
            for i, v in enumerate(vals)]
sw = sweep("min_shot_sec")
V["SW_SHOT_AGREE"] = " ".join(f"({v},{100 * a:.2f})" for v, a, c in sw)
V["SW_SHOT_CPM"] = " ".join(f"({v},{c:.2f})" for v, a, c in sw)
sc = sweep("switch_cost_sec")
best = max(sc, key=lambda r: r[1])
short = [r for r in sw if r[0] <= 3]
V["SW_DA"] = f"{100 * (max(r[1] for r in short) - min(r[1] for r in short)):.1f}"
V["SW_CPM_HI"], V["SW_CPM_LO"] = f"{max(r[2] for r in short):.1f}", f"{min(r[2] for r in short):.1f}"
V["SC_BEST_V"] = f"{best[0]:g}"
V["SC_BEST_AGREE"] = pc(best[1])
V["SC_BEST_CPM"] = f"{best[2]:.1f}"

disc = HERE / "discussion.json"
V.update(json.loads(disc.read_text()) if disc.exists() else {})
import shutil
shutil.copy(ROOT / "docs" / "img" / "desk.jpg", HERE / "desk.jpg")
shutil.copy(ROOT / "docs" / "presentation" / "img" / "timeline.png", HERE / "timeline.png")
tex = (HERE / "report_template.tex").read_text()
for _ in range(2):  # twice: the discussion texts may contain placeholders themselves
    for k, v in V.items():
        tex = tex.replace(f"@@{k}@@", v)
assert "@@" not in tex, [l for l in tex.splitlines() if "@@" in l][:3]
(HERE / "report.tex").write_text(tex)
for _ in range(2):
    r = subprocess.run(["pdflatex", "-interaction=nonstopmode", "-halt-on-error", "report.tex"], cwd=HERE, capture_output=True, text=True)
    if r.returncode:
        print(r.stdout[-3000:])
        sys.exit(1)
shutil.copy(HERE / "report.pdf", HERE / "ASD-Director_report.pdf")
pages = subprocess.run(["pdfinfo", str(HERE / "report.pdf")], capture_output=True, text=True).stdout
print([l for l in pages.splitlines() if l.startswith("Pages")][0])

# ---- the same numbers as markdown for the repository (docs/results.md)
md = ["# Results on the AMI Meeting Corpus", "",
      f"{V['N_WORD'].capitalize()} ({V['MEETINGS']}; {V['MIN']} min, four close-ups and a room view, "
      f"{'four headsets' if HAS_MICS else 'one headset'}). Generated by `docs/report/make_report.py` from "
      "`results/ami_results.json` (`tools/ami_experiments.py`).", "",
      "## Speaker detection: average precision (%)", "",
      "| Evidence | " + " | ".join(x["session"] for x in S) + " | Mean |",
      "|---|" + "---:|" * (len(S) + 1)]
for label, key, _ in models:
    md.append(f"| {label} | " + " | ".join(pc(ap(key, x)) for x in S) + f" | {pc(ap(key))} |")
md += ["", "## Directors against the reference cut (mean over meetings)", "",
       "| Director | Agreement % | Cut P | Cut R | Cut F1 (±0.5 s) | Cuts/min | Speaker close-up % |",
       "|---|---:|---:|---:|---:|---:|---:|"]
for label, src, m in dirs:
    md.append(f"| {label} | {pc(dm(src, m, 'agreement'))} | {dm(src, m, 'cut_precision'):.2f} | {dm(src, m, 'cut_recall'):.2f} | "
              f"{dm(src, m, 'cut_f1'):.2f} | {dm(src, m, 'cuts_per_min'):.1f} | {pc(dm(src, m, 'speaker_closeup'))} |")
md.append(f"| Reference (true speech) | 100.0 | 1.00 | 1.00 | 1.00 | {V['CPM_REF']} | {V['CLOSE_REF']} |")
md += ["", "The reference cut is the default rule director applied to the true speech labels (manual word timings).", ""]
(ROOT / "docs" / "results.md").write_text("\n".join(md), encoding="utf-8")
print("-> docs/results.md")
