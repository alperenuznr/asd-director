"""Assign face tracks of one camera to the people that camera is set up to show."""
from __future__ import annotations

from typing import List

import numpy as np

from .config import CameraConfig
from .faces.tracker import Track

BACKGROUND_RATIO = 0.55  # tracks smaller than this fraction of the main face in a slot are background people


def assign_tracks(tracks: List[Track], cam: CameraConfig, frame_width: int) -> List[Track]:
    """Set ``track.person`` for tracks that belong to a configured person; returns the assigned tracks.

    Rules (fixed studio cameras):
      * each person gets a horizontal slot: the configured ``x`` range, or an equal split of
        the frame in the configured left-to-right order;
      * a track belongs to the slot containing its mean centre;
      * inside a slot only faces at least ``BACKGROUND_RATIO`` x the largest face count
        (smaller faces are people in the background).
    """
    n = len(cam.people)
    if n == 0 or not tracks:
        return []
    slots = []
    for i, p in enumerate(cam.people):
        lo, hi = p.x if p.x else (i / n, (i + 1) / n)
        slots.append((p.id, lo * frame_width, hi * frame_width))
    assigned: list[Track] = []
    for pid, lo, hi in slots:
        cands = [t for t in tracks if lo <= t.mean_center_x() < hi]
        if not cands:
            continue
        biggest = max(t.mean_size() for t in cands)
        cands = [t for t in cands if t.mean_size() >= BACKGROUND_RATIO * biggest]
        # one face per person at a time: among tracks overlapping in time keep the largest
        kept: list[Track] = []
        for t in sorted(cands, key=lambda t: -t.mean_size()):
            overlap = max((_overlap(t, k) for k in kept), default=0)
            if overlap < 0.5 * len(t):
                kept.append(t)
        for t in kept:
            t.person = pid
            assigned.append(t)
    return assigned


def _overlap(a: Track, b: Track) -> int:
    return max(0, min(a.end, b.end) - max(a.start, b.start))


def person_score_series(tracks: List[Track], person: str, n_frames: int, frame_offset: int = 0) -> np.ndarray:
    """Max speaking probability of a person's tracks per master frame; NaN where not visible."""
    out = np.full(n_frames, np.nan)
    for t in tracks:
        if t.person != person or t.scores is None:
            continue
        idx = t.frames + frame_offset
        ok = (idx >= 0) & (idx < n_frames)
        cur = out[idx[ok]]
        out[idx[ok]] = np.where(np.isnan(cur), t.scores[ok], np.maximum(cur, t.scores[ok]))
    return out
