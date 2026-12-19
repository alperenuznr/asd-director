"""Turn an AMI Meeting Corpus recording into an ASD-Director session.

The AMI corpus (CC BY 4.0, https://groups.inf.ed.ac.uk/ami/) records four-person meetings with
four close-up cameras, room-view cameras and one headset microphone per person, all on a common
timeline. This script cuts an excerpt, converts the DivX videos to H.264 (25 fps) so that both the
pipeline and the browser can read them, trims the headsets, mixes them into the master track and
writes the speech ground truth from the manual word timings.

    python tools/ami_prepare.py --meeting IS1009b --signals amicorpus/ --annotations ami_manual/ \
        --start 0 --duration 600 --out sessions/IS1009b

``--signals`` is the folder that holds ``<meeting>/video/*.avi`` and ``<meeting>/audio/*.wav``
(the layout of the AMI download), ``--annotations`` the unzipped ``ami_public_manual_1.6.2.zip``.
"""
from __future__ import annotations

import argparse
import csv
import subprocess
import wave
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np
import yaml

NS = "{http://nite.sourceforge.net/}"
SR = 16000

# Room-view cameras and who they show (left to right, horizontal regions of the frame as 0-1).
# Positions are given by participant seat; seats are mapped to agents with the close-up camera numbers
# (Closeup1..4 face seats 1..4) from meetings.xml.
ROOM_VIEWS = {
    # IDIAP rooms (IS meetings): C = centre view of the whole table, L / R = side views of two people each
    "IS": {
        "C": {"shot": "wide", "seats": None},
        "L": {"shot": "two-shot", "seats": None},
        "R": {"shot": "two-shot", "seats": None},
    },
    # Edinburgh rooms (ES meetings): Corner = wide view; Overhead looks down on the table (no faces)
    "ES": {
        "Corner": {"shot": "wide", "seats": None},
    },
}


def run(cmd: list[str]) -> None:
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def speakers(annotations: Path, meeting: str) -> dict:
    """agent letter -> {'channel': int, 'camera': 'Closeup2', 'role': 'PM', 'global_name': ...}"""
    root = ET.parse(annotations / "corpusResources" / "meetings.xml").getroot()
    for m in root.iter("meeting"):
        if m.get("observation") == meeting:
            return {s.get("nxt_agent"): {"channel": int(s.get("channel")), "camera": s.get("camera"),
                                         "role": s.get("role"), "global_name": s.get("global_name")}
                    for s in m.iter("speaker")}
    raise KeyError(meeting)


def speech_intervals(annotations: Path, meeting: str, agent: str, gap: float = 0.3) -> list[tuple[float, float]]:
    """Speech of one participant from the manual word timings; pauses shorter than ``gap`` are filled."""
    path = annotations / "words" / f"{meeting}.{agent}.words.xml"
    root = ET.parse(path).getroot()
    spans = []
    for w in root:
        tag = w.tag.split("}")[-1]
        if tag not in ("w", "vocalsound"):
            continue
        if tag == "vocalsound" and w.get("type") not in ("laugh",):
            continue
        s, e = w.get("starttime"), w.get("endtime")
        if s is None or e is None:
            continue
        s, e = float(s), float(e)
        if e > s:
            spans.append((s, e))
    spans.sort()
    merged: list[list[float]] = []
    for s, e in spans:
        if merged and s - merged[-1][1] <= gap:
            merged[-1][1] = max(merged[-1][1], e)
        else:
            merged.append([s, e])
    return [(s, e) for s, e in merged]


def read_wav(path: Path) -> np.ndarray:
    with wave.open(str(path)) as w:
        assert w.getframerate() == SR and w.getnchannels() == 1 and w.getsampwidth() == 2, path
        return np.frombuffer(w.readframes(w.getnframes()), np.int16)


def write_wav(path: Path, x: np.ndarray) -> None:
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(x.astype(np.int16).tobytes())


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--meeting", required=True)
    ap.add_argument("--signals", required=True, type=Path)
    ap.add_argument("--annotations", required=True, type=Path)
    ap.add_argument("--start", type=float, default=0.0)
    ap.add_argument("--duration", type=float, default=600.0)
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--room-views", default="", help='JSON: {"C": ["D","B","A","C"], "L": ["A","D"], ...} '
                                                     "people left to right in each room view")
    ap.add_argument("--video-only", action="store_true", help="convert the cameras only (audio not downloaded yet)")
    args = ap.parse_args()

    import json
    m, src, out = args.meeting, args.signals / args.meeting, args.out
    (out / "video").mkdir(parents=True, exist_ok=True)
    (out / "audio").mkdir(parents=True, exist_ok=True)
    spk = speakers(args.annotations, m)
    agents = sorted(spk)
    room_people = json.loads(args.room_views) if args.room_views else {}

    # ---- video: DivX AVI -> H.264 MP4, 25 fps, excerpt
    cams = []
    for a in agents:
        cams.append({"id": spk[a]["camera"].replace("Closeup", "Close"), "src": f"{m}.{spk[a]['camera']}.avi",
                     "people": [a], "shot": "closeup"})
    cams.sort(key=lambda c: c["id"])
    for view, info in ROOM_VIEWS.get(m[:2], {}).items():
        if view in room_people:
            if (src / "video" / f"{m}.{view}.avi").exists():
                cams.append({"id": view, "src": f"{m}.{view}.avi", "people": room_people[view], "shot": info["shot"]})
    for c in cams:
        dst = out / "video" / f"{c['id']}.mp4"
        if not dst.exists():
            run(["ffmpeg", "-y", "-v", "error", "-ss", str(args.start), "-i", str(src / "video" / c["src"]),
                 "-t", str(args.duration), "-an", "-vf", "fps=25", "-c:v", "libx264", "-preset", "veryfast",
                 "-crf", "20", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(dst)])

    if args.video_only:
        print(f"{m}: {len(cams)} cameras converted (video only)")
        return

    # ---- audio: headsets (one per person) and their mix as the master track
    n = int(round(args.duration * SR))
    tracks = {}
    for a in agents:
        dst = out / "audio" / f"mic_{a}.wav"
        if not dst.exists() and not (src / "audio" / f"{m}.Headset-{spk[a]['channel']}.wav").exists():
            print(f"  headset of {a} not downloaded: no mic for {a}")
            continue
        if not dst.exists():
            run(["ffmpeg", "-y", "-v", "error", "-ss", str(args.start), "-i",
                 str(src / "audio" / f"{m}.Headset-{spk[a]['channel']}.wav"), "-t", str(args.duration),
                 "-ac", "1", "-ar", str(SR), "-c:a", "pcm_s16le", str(dst)])
        x = read_wav(dst).astype(np.float32)
        tracks[a] = np.pad(x, (0, max(0, n - len(x))))[:n]
    mix = sum(tracks.values())
    peak = float(np.abs(mix).max()) or 1.0
    write_wav(out / "audio" / "master.wav", np.clip(mix * min(1.0, 30000.0 / peak), -32768, 32767))

    # ---- ground truth: who speaks when (manual word timings)
    t0, t1 = args.start, args.start + args.duration
    with open(out / "speech.csv", "w", newline="", encoding="utf-8") as f:
        wr = csv.writer(f)
        wr.writerow(["person", "start", "end"])
        for a in agents:
            for s, e in speech_intervals(args.annotations, m, a):
                if e <= t0 or s >= t1:
                    continue
                wr.writerow([a, round(max(s, t0) - t0, 3), round(min(e, t1) - t0, 3)])

    # ---- session.yaml
    session = {
        "name": f"AMI {m}",
        "fps": 25,
        "people": agents,
        "person_info": {a: {"role": spk[a]["role"], "camera": spk[a]["camera"]} for a in agents},
        "audio": {"master": "audio/master.wav", "mics": {a: {"file": f"audio/mic_{a}.wav", "offset": 0} for a in agents if a in tracks}},
        # faces in the wide room views are small and mostly in profile: the close-ups carry the visual
        # evidence, the wide views are used as cutaways and for overlaps (no face analysis)
        "cameras": [{"id": c["id"], "file": f"video/{c['id']}.mp4", "shot": c["shot"], "offset": 0,
                     "reel": c["id"].upper()[:8], "asd": c["shot"] == "closeup",
                     "people": c["people"]} for c in cams],
        "analysis": {"height": 288, "asd_model": "lr_asd", "asd_variant": "talkset", "fast": True},
        "evaluation": {"reference_speech": "speech.csv"},
        "source": {"corpus": "AMI Meeting Corpus (CC BY 4.0)", "meeting": m, "start_sec": args.start,
                   "duration_sec": args.duration},
    }
    (out / "session.yaml").write_text(yaml.safe_dump(session, sort_keys=False, allow_unicode=True), encoding="utf-8")
    print(f"{m}: {len(cams)} cameras, {len(agents)} people -> {out}")


if __name__ == "__main__":
    main()
