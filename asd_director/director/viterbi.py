"""Optimisation-based director: best camera sequence under a per-cut penalty (dynamic programming).

Each camera earns a per-frame utility from the speaking probabilities of the people it shows;
switching cameras costs ``switch_cost_sec * fps`` utility units, i.e. a cut is only made when
the new camera is better for long enough. This is the learnable baseline for the thesis
(utilities and penalty can later be fitted to editor decisions).
"""
from __future__ import annotations

from typing import Dict, List

import numpy as np

from ..config import CameraConfig, DirectorConfig
from .base import CameraPicker, enforce_min_shot, moving_average


def camera_utilities(probs: Dict[str, np.ndarray], cameras: List[CameraConfig], avail: Dict[str, np.ndarray],
                     fps: int, cfg: DirectorConfig) -> np.ndarray:
    n = len(next(iter(probs.values())))
    w = max(1, int(round(cfg.smooth_sec * fps)))
    sm = {p: moving_average(np.nan_to_num(x, nan=0.0), w) for p, x in probs.items()}
    U = np.zeros((len(cameras), n))
    for i, c in enumerate(cameras):
        ids = [p for p in c.person_ids if p in sm]
        if not ids:
            s = np.zeros(n)
        elif len(ids) == 1:
            s = sm[ids[0]].copy()
        else:
            # a multi-person shot is best when at least two of its people speak (second-highest
            # probability), and still a fallback that shows a single speaker at half value
            srt = np.sort(np.stack([sm[p] for p in ids]), axis=0)
            s = np.maximum(srt[-2], 0.5 * srt[-1])
        if c.shot == "wide":
            s = s + cfg.wide_bias
        a = avail.get(c.id)
        U[i] = np.where(a, s, -1e6) if a is not None else s
    return U


def viterbi_director(probs: Dict[str, np.ndarray], cameras: List[CameraConfig], avail: Dict[str, np.ndarray],
                     fps: int, cfg: DirectorConfig) -> np.ndarray:
    U = camera_utilities(probs, cameras, avail, fps, cfg)
    C, n = U.shape
    penalty = cfg.switch_cost_sec * fps
    dp = U[:, 0].copy()
    back = np.zeros((n, C), np.int16)
    for t in range(1, n):
        best = int(np.argmax(dp))
        stay = dp
        move = dp[best] - penalty
        choose_move = move > stay
        back[t] = np.where(choose_move, best, np.arange(C))
        dp = np.where(choose_move, move, stay) + U[:, t]
    path = np.zeros(n, np.int64)
    path[-1] = int(np.argmax(dp))
    for t in range(n - 1, 0, -1):
        path[t - 1] = back[t, path[t]]
    labels = np.array([cameras[i].id for i in path], dtype=object)
    labels = enforce_min_shot(labels, max(1, int(round(cfg.min_shot_sec * fps))))
    return CameraPicker(cameras, avail).repair(labels)
