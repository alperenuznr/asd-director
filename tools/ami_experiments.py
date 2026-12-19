"""Experiments on prepared AMI sessions (see tools/ami_prepare.py).

For every session folder:
  1. full analysis with the default model (LR-ASD, TalkSet weights)            -> <session>/out
  2. the same face tracks scored by the other ASD models (no new detection)    -> <session>/out_<model>
  3. directors (rules, Viterbi) on microphones / faces / fusion vs the reference cut
  4. a sweep of the main director settings
Writes results/ami_results.json, used by the report and the slides.

    python tools/ami_experiments.py sessions/ --models lr_asd:talkset,light_asd:talkset
"""
from __future__ import annotations

import argparse
import json
import shutil
import time
from dataclasses import replace
from pathlib import Path

import numpy as np
import yaml

from asd_director.config import DirectorConfig, load_config
from asd_director.director import direct, labels_to_shots
from asd_director.evaluate import asd_metrics, load_speech_labels, speaker_coverage, timeline_metrics
from asd_director.pipeline import analyse, fuse, load_analysis


def cut_stats(labels, fps):
    shots = labels_to_shots(labels)
    lens = np.array([s.length for s in shots]) / fps
    minutes = len(labels) / fps / 60
    return {"shots": len(shots), "cuts_per_min": round((len(shots) - 1) / minutes, 3), "mean_shot_sec": round(float(lens.mean()), 3)}


def evaluate_session(folder: Path, models: list[tuple[str, str]], log=print) -> dict:
    cfg = load_config(folder / "session.yaml")
    res = {"session": folder.name, "name": cfg.name, "models": {}, "directors": [], "sweeps": {}}
    t0 = time.time()
    main_out = folder / "out"
    a = load_analysis(main_out) if (main_out / "work" / "analysis.pkl").exists() else analyse(cfg, main_out, log)
    res["analysis_sec"] = round(time.time() - t0, 1)
    n, fps = a["n_frames"], cfg.fps
    truth = load_speech_labels(cfg.path(cfg.reference_speech), cfg.people, fps, n)
    res["minutes"] = round(n / fps / 60, 2)
    res["speech_share"] = {p: round(float(y.mean()), 4) for p, y in truth.items()}
    res["overlap_share"] = round(float((np.vstack(list(truth.values())).sum(0) >= 2).mean()), 4)
    res["tracks_per_camera"] = {k: len(v) for k, v in a["camera_tracks"].items()}
    info = (yaml.safe_load((folder / "session.yaml").read_text(encoding="utf-8")) or {}).get("person_info", {})
    res["roles"] = {p: (info.get(p) or {}).get("role", "") for p in cfg.people}
    # microphone evidence only when every person has a headset (a partial set would mix evidence types)
    all_mics = set(a["mics"]) >= set(cfg.people)
    res["mics"] = sorted(a["mics"])

    # ---- ASD: every model on the same face tracks, plus microphones and fusion
    for model, variant in models:
        key = f"{model}_{variant}"
        if (model, variant) == (cfg.asd_model, cfg.asd_variant):
            am = a
        else:
            out = folder / f"out_{key}"
            (out / "work").mkdir(parents=True, exist_ok=True)
            for f in (main_out / "work").glob("faces_*.pkl"):
                shutil.copy(f, out / "work" / f.name)
            for f in (main_out / "work").glob("*.wav"):
                if not (out / "work" / f.name).exists():
                    shutil.copy(f, out / "work" / f.name)
            t1 = time.time()
            am = load_analysis(out) if (out / "work" / "analysis.pkl").exists() else analyse(
                replace(cfg, asd_model=model, asd_variant=variant), out, log)
            res.setdefault("model_sec", {})[key] = round(time.time() - t1, 1)
        res["models"][key] = asd_metrics({p: np.nan_to_num(v, nan=0.0) for p, v in am["visual"].items()}, truth)
        if all_mics:
            res["models"][key + "+mics"] = asd_metrics(fuse(am["visual"], am["mics"], cfg.visual_weight), truth)
    if all_mics:
        res["models"]["mics"] = asd_metrics(a["mics"], truth)

    # ---- directors against the reference cut (default rules on the true speech)
    truth_p = {p: y.astype(float) for p, y in truth.items()}
    oracle = direct(truth_p, cfg.cameras, a["avail"], fps, DirectorConfig())
    res["reference"] = {**cut_stats(oracle, fps), **speaker_coverage(oracle, truth, cfg.cameras)}
    res["reference_shots"] = [[str(s.camera), round(s.start / fps, 2), round(s.end / fps, 2)] for s in labels_to_shots(oracle)]
    sources = {"faces": {p: np.nan_to_num(v, nan=0.0) for p, v in a["visual"].items()}}
    if all_mics:
        sources["mics"] = a["mics"]
        sources["fused"] = fuse(a["visual"], a["mics"], cfg.visual_weight)
    main_src = "fused" if all_mics else "faces"
    res["main_source"] = main_src
    for sname, probs in sources.items():
        for method in ("rules", "viterbi"):
            lab = direct(probs, cfg.cameras, a["avail"], fps, DirectorConfig(method=method))
            tm = timeline_metrics(lab, oracle, fps)
            if sname == main_src and method == "rules":
                res["auto_shots"] = [[str(s.camera), round(s.start / fps, 2), round(s.end / fps, 2)] for s in labels_to_shots(lab)]
            res["directors"].append({"source": sname, "method": method, **cut_stats(lab, fps),
                                     "agreement": tm["agreement"], "cut_f1": tm["cut_f1"],
                                     "cut_precision": tm["cut_precision"], "cut_recall": tm["cut_recall"],
                                     **speaker_coverage(lab, truth, cfg.cameras)})
    # naive baseline without editing rules: every frame, the close-up of the person with the highest score
    close = {c.person_ids[0]: c.id for c in cfg.cameras if c.shot == "closeup"}
    for sname, probs in sources.items():
        stack = np.vstack([probs[p][:n] for p in cfg.people])
        naive = np.array([close[cfg.people[i]] for i in stack.argmax(0)], dtype=object)
        tm = timeline_metrics(naive, oracle, fps)
        res["directors"].append({"source": sname, "method": "argmax", **cut_stats(naive, fps), "agreement": tm["agreement"],
                                 "cut_f1": tm["cut_f1"], "cut_precision": tm["cut_precision"], "cut_recall": tm["cut_recall"],
                                 **speaker_coverage(naive, truth, cfg.cameras)})

    # baseline: the wide shot for the whole recording
    wide = next((c.id for c in cfg.cameras if c.shot == "wide"), None)
    if wide is not None:
        lab = np.array([wide] * n, dtype=object)
        tm = timeline_metrics(lab, oracle, fps)
        res["directors"].append({"source": "none", "method": "always_wide", **cut_stats(lab, fps),
                                 "agreement": tm["agreement"], "cut_f1": tm["cut_f1"], "cut_precision": tm["cut_precision"],
                                 "cut_recall": tm["cut_recall"], **speaker_coverage(lab, truth, cfg.cameras)})

    # ---- sweeps (main evidence)
    probs = sources[main_src]
    for name, values, method in [("min_shot_sec", [0.5, 1, 1.5, 2, 3, 4, 6], "rules"),
                                 ("min_turn_sec", [0, 0.4, 0.8, 1.2, 1.6, 2.4], "rules"),
                                 ("switch_cost_sec", [0, 0.25, 0.5, 1, 1.5, 2, 3], "viterbi")]:
        rows = []
        for v in values:
            lab = direct(probs, cfg.cameras, a["avail"], fps, DirectorConfig(method=method, **{name: v}))
            tm = timeline_metrics(lab, oracle, fps)
            rows.append({"value": v, "agreement": tm["agreement"], "cut_f1": tm["cut_f1"], **cut_stats(lab, fps),
                         **speaker_coverage(lab, truth, cfg.cameras)})
        res["sweeps"][name] = rows
    # cut F1 at several tolerances (main evidence, both directors)
    res["cut_tolerance"] = []
    for tol in [0.5, 1.0, 1.5, 2.0, 3.0]:
        row = {"tolerance": tol}
        for method in ("rules", "viterbi"):
            lab = direct(probs, cfg.cameras, a["avail"], fps, DirectorConfig(method=method))
            row[method] = timeline_metrics(lab, oracle, fps, tolerance_sec=tol)["cut_f1"]
        res["cut_tolerance"].append(row)
    if not all_mics:
        return res
    vw_rows = []
    for w in [0, 0.2, 0.4, 0.6, 0.8, 1.0]:
        pr = fuse(a["visual"], a["mics"], w)
        m = asd_metrics(pr, truth)
        lab = direct(pr, cfg.cameras, a["avail"], fps, DirectorConfig())
        tm = timeline_metrics(lab, oracle, fps)
        vw_rows.append({"value": w, "mean_ap": m["mean_ap"], "agreement": tm["agreement"], "cut_f1": tm["cut_f1"]})
    res["sweeps"]["visual_weight"] = vw_rows
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("sessions", type=Path)
    ap.add_argument("--models", default="lr_asd:talkset,light_asd:talkset")
    ap.add_argument("--only", default="")
    ap.add_argument("--out", type=Path, default=Path("results/ami_results.json"))
    args = ap.parse_args()
    models = [tuple(m.split(":")) for m in args.models.split(",")]
    folders = [f.parent for f in sorted(args.sessions.glob("*/session.yaml"))]
    if args.only:
        folders = [f for f in folders if f.name in args.only.split(",")]
    results = json.loads(args.out.read_text()) if args.out.exists() else {}
    for f in folders:
        print(f"== {f.name}", flush=True)
        results[f.name] = evaluate_session(f, models)
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(results, indent=1))
    print(f"-> {args.out}")


if __name__ == "__main__":
    main()
