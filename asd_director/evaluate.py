"""Compare automatic decisions with an editor's timeline, and ASD scores with speech labels."""
from __future__ import annotations

import csv
import re
from pathlib import Path
from typing import Dict, Sequence

import numpy as np

from .config import SessionConfig
from .director.base import runs
from .export import RECORD_START, reel_name
from .media import tc_to_frames

EDL_EVENT = re.compile(
    r"^\s*(\d+)\s+(\S+)\s+(\S+)\s+(\S+)\s+(?:\d+\s+)?(\d\d:\d\d:\d\d[:;]\d\d)\s+(\d\d:\d\d:\d\d[:;]\d\d)\s+"
    r"(\d\d:\d\d:\d\d[:;]\d\d)\s+(\d\d:\d\d:\d\d[:;]\d\d)")


# ----------------------------------------------------------------------------- loading references

def _camera_lookup(cfg: SessionConfig) -> Dict[str, str]:
    look = {}
    for c in cfg.cameras:
        for key in {c.id, reel_name(c), Path(c.file).name, Path(c.file).stem, c.reel or ""}:
            if key:
                look[key.lower()] = c.id
    return look


def load_reference_timeline(path: str | Path, cfg: SessionConfig, n_frames: int) -> np.ndarray:
    """Per-frame camera ids from an editor's EDL (video events), CSV (start,end,camera) or OTIO file."""
    path = Path(path)
    fps = cfg.fps
    look = _camera_lookup(cfg)
    labels = np.array([None] * n_frames, dtype=object)

    def put(cam_key: str, s: int, e: int):
        cam = look.get(cam_key.lower())
        if cam is not None:
            labels[max(0, s):min(n_frames, e)] = cam

    suffix = path.suffix.lower()
    if suffix == ".edl":
        events = []
        clip_name = None
        for line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
            m = EDL_EVENT.match(line)
            if m and "V" in m.group(3).upper():
                events.append([m.group(2), tc_to_frames(m.group(7), fps), tc_to_frames(m.group(8), fps)])
            elif line.startswith("* FROM CLIP NAME:") and events:
                clip_name = line.split(":", 1)[1].strip()
                events[-1].append(clip_name)
        if not events:
            return labels
        rec0 = int(RECORD_START * fps) if min(e[1] for e in events) >= int(RECORD_START * fps) else 0
        for ev in events:
            key = ev[3] if len(ev) > 3 and ev[3].lower() in look else ev[0]
            put(key, ev[1] - rec0, ev[2] - rec0)
    elif suffix == ".csv":
        with open(path, encoding="utf-8") as f:
            for row in csv.DictReader(f):
                put(row["camera"], int(round(float(row["start"]) * fps)), int(round(float(row["end"]) * fps)))
    elif suffix == ".otio":
        try:
            import opentimelineio as otio
        except ImportError as e:  # optional: pip install "asd-director[otio]"
            raise ImportError("Reading an .otio reference needs the opentimelineio package "
                              "(pip install opentimelineio), or export the editor's cut as an EDL instead.") from e
        tl = otio.adapters.read_from_file(str(path))
        for track in tl.video_tracks()[:1]:
            for clip in track.find_clips():
                rng = clip.trimmed_range_in_parent()
                s = int(round(rng.start_time.to_seconds() * fps))
                put(clip.name, s, s + int(round(rng.duration.to_seconds() * fps)))
    else:
        raise ValueError(f"Unsupported reference format: {path.suffix}")
    return labels


def load_speech_labels(path: str | Path, people: Sequence[str], fps: int, n_frames: int) -> Dict[str, np.ndarray]:
    """CSV with columns person,start,end (seconds) -> person -> bool per frame."""
    out = {p: np.zeros(n_frames, bool) for p in people}
    with open(path, encoding="utf-8") as f:
        for row in csv.DictReader(f):
            p = row["person"]
            if p in out:
                s, e = int(round(float(row["start"]) * fps)), int(round(float(row["end"]) * fps))
                out[p][max(0, s):min(n_frames, e)] = True
    return out


# ----------------------------------------------------------------------------- metrics

def cut_points(labels: Sequence) -> np.ndarray:
    return np.array([s for _, s, _ in runs(list(labels))[1:]], dtype=int)


def match_cuts(pred: np.ndarray, ref: np.ndarray, tol: int) -> int:
    """Greedy one-to-one matching of cut times within ``tol`` frames; returns #matches."""
    used = np.zeros(len(ref), bool)
    hits = 0
    for p in pred:
        if len(ref) == 0:
            break
        d = np.abs(ref - p).astype(float)
        d[used] = np.inf
        j = int(np.argmin(d))
        if d[j] <= tol:
            used[j] = True
            hits += 1
    return hits


def timeline_metrics(pred: np.ndarray, ref: np.ndarray, fps: int, tolerance_sec: float = 0.5) -> dict:
    valid = np.array([r is not None for r in ref])
    n = int(valid.sum())
    if n == 0:
        return {"frames_compared": 0}
    agree = float(np.mean([p == r for p, r in zip(pred[valid], ref[valid])]))
    pc, rc = cut_points(pred), cut_points(ref)
    hits = match_cuts(pc, rc, int(round(tolerance_sec * fps)))
    prec = hits / len(pc) if len(pc) else 0.0
    rec = hits / len(rc) if len(rc) else 0.0
    f1 = 2 * prec * rec / (prec + rec) if prec + rec else 0.0
    minutes = len(pred) / fps / 60.0

    def shot_stats(lbl):
        lens = np.array([e - s for _, s, e in runs(list(lbl))]) / fps
        return {"shots": int(len(lens)), "cuts_per_min": round((len(lens) - 1) / minutes, 2) if minutes else 0,
                "mean_shot_sec": round(float(lens.mean()), 2), "median_shot_sec": round(float(np.median(lens)), 2)}

    cams = sorted({str(x) for x in pred if x is not None} | {str(x) for x in ref if x is not None})
    confusion = {r: {p: int(sum(1 for a, b in zip(pred[valid], ref[valid]) if a == p and b == r)) for p in cams}
                 for r in cams}
    return {
        "frames_compared": n,
        "agreement": round(agree, 4),
        "cut_precision": round(prec, 4), "cut_recall": round(rec, 4), "cut_f1": round(f1, 4),
        "cut_tolerance_sec": tolerance_sec,
        "pred": shot_stats(pred), "ref": shot_stats(ref[valid]),
        "confusion_ref_rows_pred_cols": confusion,
    }


def average_precision(scores: np.ndarray, labels: np.ndarray) -> float:
    """Area under the precision-recall curve (step interpolation, as sklearn's average_precision)."""
    order = np.argsort(-scores, kind="mergesort")
    y = labels[order].astype(float)
    if y.sum() == 0:
        return float("nan")
    tp = np.cumsum(y)
    precision = tp / np.arange(1, len(y) + 1)
    return float(np.sum(precision * y) / y.sum())


def asd_metrics(probs: Dict[str, np.ndarray], truth: Dict[str, np.ndarray], threshold: float = 0.5) -> dict:
    res = {}
    for p, y in truth.items():
        if p not in probs:
            continue
        x = np.nan_to_num(probs[p], nan=0.0)
        n = min(len(x), len(y))
        x, yy = x[:n], y[:n]
        pred = x >= threshold
        tp = float(np.sum(pred & yy)); fp = float(np.sum(pred & ~yy)); fn = float(np.sum(~pred & yy))
        prec = tp / (tp + fp) if tp + fp else 0.0
        rec = tp / (tp + fn) if tp + fn else 0.0
        res[p] = {"ap": round(average_precision(x, yy), 4),
                  "f1": round(2 * prec * rec / (prec + rec), 4) if prec + rec else 0.0}
    aps = [v["ap"] for v in res.values() if v["ap"] == v["ap"]]
    res["mean_ap"] = round(float(np.mean(aps)), 4) if aps else None
    return res


def speaker_coverage(labels: Sequence, truth: Dict[str, np.ndarray], cameras) -> dict:
    """Editor-independent check of a cut, over the frames where exactly one person speaks:

    * ``speaker_visible``: the program camera shows the speaker (close-up, two-shot or wide);
    * ``speaker_closeup``: the program camera is the speaker's own close-up.
    """
    people_of = {c.id: set(c.person_ids) for c in cameras}
    closeup_of = {c.id: c.person_ids[0] for c in cameras if c.shot == "closeup" and len(c.person_ids) == 1}
    names = list(truth)
    if not names:
        return {}
    n = min(len(labels), *(len(truth[p]) for p in names))
    stack = np.vstack([truth[p][:n] for p in names])
    single = stack.sum(axis=0) == 1
    frames = np.flatnonzero(single)
    if len(frames) == 0:
        return {"single_speaker_frames": 0}
    who = np.array(names)[stack[:, frames].argmax(axis=0)]
    vis = close = 0
    for f, p in zip(frames, who):
        cam = labels[f]
        if cam is None:
            continue
        vis += p in people_of.get(cam, ())
        close += closeup_of.get(cam) == p
    return {"single_speaker_frames": int(len(frames)),
            "speaker_visible": round(vis / len(frames), 4),
            "speaker_closeup": round(close / len(frames), 4)}
