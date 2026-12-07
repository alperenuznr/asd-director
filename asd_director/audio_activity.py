"""Speech activity from per-person microphone channels (the cue commercial tools rely on).

Each person's activity combines (a) loudness above that mic's own noise floor and
(b) dominance over the other mics, which suppresses bleed (crosstalk) from other speakers.
"""
from __future__ import annotations

from typing import Dict

import numpy as np


def frame_db(audio: np.ndarray, sr: int, fps: int, n_frames: int) -> np.ndarray:
    hop = sr // fps
    x = audio.astype(np.float64) / 32768.0
    need = n_frames * hop
    if len(x) < need:
        x = np.concatenate([x, np.zeros(need - len(x))])
    x = x[:need].reshape(n_frames, hop)
    rms = np.sqrt(np.mean(x ** 2, axis=1) + 1e-12)
    return 20 * np.log10(rms + 1e-9)


def _sigmoid(z: np.ndarray) -> np.ndarray:
    return 1.0 / (1.0 + np.exp(-z))


def mic_activity(levels_db: Dict[str, np.ndarray], margin_db: float = 12.0, dominance_db: float = 6.0,
                 smooth_frames: int = 5) -> Dict[str, np.ndarray]:
    """levels_db: person -> per-frame dB. Returns person -> activity in [0, 1]."""
    people = list(levels_db)
    if not people:
        return {}
    L = np.stack([levels_db[p] for p in people])
    if smooth_frames > 1:
        k = np.ones(smooth_frames) / smooth_frames
        L = np.stack([np.convolve(row, k, mode="same") for row in L])
    floor = np.percentile(L, 10, axis=1, keepdims=True)
    loud = _sigmoid((L - floor - margin_db) / 3.0)
    out = {}
    for i, p in enumerate(people):
        others = np.delete(L, i, axis=0)
        dom = _sigmoid((L[i] - others.max(axis=0) - dominance_db) / 3.0) if len(others) else np.ones(L.shape[1])
        out[p] = loud[i] * dom
    return out
