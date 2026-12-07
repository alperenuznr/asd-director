"""Rule-based director: encodes common talk-show editing conventions explicitly."""
from __future__ import annotations

from typing import Dict, List

import numpy as np

from ..config import CameraConfig, DirectorConfig
from .base import (CameraPicker, drop_short_true_runs, enforce_min_shot, hysteresis, moving_average,
                   runs)


def speaking_states(probs: Dict[str, np.ndarray], fps: int, cfg: DirectorConfig) -> Dict[str, np.ndarray]:
    """Smoothed, hysteresis-thresholded speaking flags with backchannels removed."""
    w = max(1, int(round(cfg.smooth_sec * fps)))
    min_turn = int(round(cfg.min_turn_sec * fps))
    out = {}
    for p, x in probs.items():
        s = moving_average(np.nan_to_num(x, nan=0.0), w)
        out[p] = drop_short_true_runs(hysteresis(s, cfg.on_threshold, cfg.off_threshold), min_turn)
    return out


def rule_director(probs: Dict[str, np.ndarray], cameras: List[CameraConfig], avail: Dict[str, np.ndarray],
                  fps: int, cfg: DirectorConfig) -> np.ndarray:
    n = len(next(iter(probs.values())))
    picker = CameraPicker(cameras, avail)
    states = speaking_states(probs, fps, cfg)
    people = list(states)
    smoothed = {p: moving_average(np.nan_to_num(probs[p], nan=0.0), max(1, int(round(cfg.smooth_sec * fps))))
                for p in people}

    labels = np.array([None] * n, dtype=object)
    for t in range(n):
        active = [p for p in people if states[p][t]]
        if len(active) == 1:
            labels[t] = picker.closeup_of(active[0], t) or picker.wide_at(t)
        elif len(active) >= 2:
            if cfg.overlap_to_wide:
                labels[t] = picker.covering(active, t)
            else:
                lead = max(active, key=lambda p: smoothed[p][t])
                labels[t] = picker.closeup_of(lead, t) or picker.wide_at(t)

    # silence: hold the previous shot, or go wide when the silence is long
    silence_wide = int(round(cfg.silence_to_wide_sec * fps)) if cfg.silence_to_wide_sec else None
    for v, s, e in runs(list(labels)):
        if v is not None:
            continue
        if s == 0 or (silence_wide is not None and e - s >= silence_wide):
            for t in range(s, e):
                labels[t] = picker.wide_at(t)
        else:
            labels[s:e] = labels[s - 1]

    # cut slightly before the speech onset
    lead = int(round(cfg.lead_sec * fps))
    if lead > 0:
        labels = np.concatenate([labels[lead:], np.repeat(labels[-1:], lead)])

    labels = enforce_min_shot(labels, max(1, int(round(cfg.min_shot_sec * fps))))

    if cfg.max_closeup_sec:
        labels = insert_cutaways(labels, picker, int(cfg.max_closeup_sec * fps), int(cfg.cutaway_sec * fps))
    return picker.repair(labels)


def insert_cutaways(labels: np.ndarray, picker: CameraPicker, max_len: int, cut_len: int) -> np.ndarray:
    labels = labels.copy()
    for v, s, e in runs(list(labels)):
        if v == picker.wide:
            continue
        t = s + max_len
        while t + cut_len < e - max_len // 3:
            labels[t:t + cut_len] = picker.wide_at(t)
            t += cut_len + max_len
    return labels
