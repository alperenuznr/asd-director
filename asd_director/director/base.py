"""Shared helpers for camera-selection ("director") strategies."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence

import numpy as np

from ..config import CameraConfig


@dataclass
class Shot:
    camera: str
    start: int   # master frame, inclusive
    end: int     # master frame, exclusive

    @property
    def length(self) -> int:
        return self.end - self.start


def runs(values: Sequence) -> List[tuple]:
    """Run-length encoding: [(value, start, end_exclusive), ...]."""
    out = []
    n = len(values)
    if n == 0:
        return out
    s = 0
    for i in range(1, n + 1):
        if i == n or values[i] != values[s]:
            out.append((values[s], s, i))
            s = i
    return out


def labels_to_shots(labels: Sequence[str]) -> List[Shot]:
    return [Shot(str(v), s, e) for v, s, e in runs(list(labels)) if v is not None]


def shots_to_labels(shots: List[Shot], n: int) -> np.ndarray:
    out = np.array([None] * n, dtype=object)
    for sh in shots:
        out[max(0, sh.start):min(n, sh.end)] = sh.camera
    return out


def moving_average(x: np.ndarray, frames: int) -> np.ndarray:
    if frames <= 1:
        return x.copy()
    k = np.ones(frames) / frames
    pad = frames // 2
    xp = np.pad(x, (pad, frames - 1 - pad), mode="edge")
    return np.convolve(xp, k, mode="valid")


def hysteresis(x: np.ndarray, on: float, off: float) -> np.ndarray:
    out = np.zeros(len(x), bool)
    state = False
    for i, v in enumerate(x):
        state = (v >= off) if state else (v >= on)
        out[i] = state
    return out


def drop_short_true_runs(b: np.ndarray, min_len: int) -> np.ndarray:
    b = b.copy()
    for v, s, e in runs(list(b)):
        if v and e - s < min_len:
            b[s:e] = False
    return b


def enforce_min_shot(labels: np.ndarray, min_len: int) -> np.ndarray:
    """Merge every shot shorter than ``min_len`` frames into the shot before it (hold the camera)."""
    labels = labels.copy()
    while True:
        r = runs(list(labels))
        short = [i for i, (_, s, e) in enumerate(r) if e - s < min_len]
        if not short or len(r) == 1:
            return labels
        i = short[0]
        _, s, e = r[i]
        labels[s:e] = r[i - 1][0] if i > 0 else r[i + 1][0]


class CameraPicker:
    """Answers 'which camera shows this set of speakers best?' for a camera setup."""

    def __init__(self, cameras: List[CameraConfig], avail: Dict[str, np.ndarray]):
        self.cameras = cameras
        self.avail = avail
        wides = [c for c in cameras if c.shot == "wide"]
        self.wide = (wides[0] if wides else max(cameras, key=lambda c: len(c.people))).id

    def ok(self, cam_id: str, t: int) -> bool:
        a = self.avail.get(cam_id)
        return True if a is None else bool(a[t])

    def wide_at(self, t: int) -> str:
        if self.ok(self.wide, t):
            return self.wide
        for c in sorted(self.cameras, key=lambda c: -len(c.people)):
            if self.ok(c.id, t):
                return c.id
        return self.wide

    def closeup_of(self, person: str, t: int) -> Optional[str]:
        cands = [c for c in self.cameras if person in c.person_ids and self.ok(c.id, t)]
        if not cands:
            return None
        cands.sort(key=lambda c: (len(c.people), c.shot != "closeup"))
        return cands[0].id

    def covering(self, people: Sequence[str], t: int) -> str:
        best, key = None, None
        for c in self.cameras:
            if not self.ok(c.id, t):
                continue
            cover = len(set(people) & set(c.person_ids))
            k = (cover, c.shot == "wide", -len(c.people))
            if key is None or k > key:
                best, key = c.id, k
        return best or self.wide_at(t)

    def repair(self, labels: np.ndarray) -> np.ndarray:
        """Replace frames whose camera is not recording with the best available wide camera."""
        labels = labels.copy()
        for t in range(len(labels)):
            if labels[t] is None or not self.ok(labels[t], t):
                labels[t] = self.wide_at(t)
        return labels
