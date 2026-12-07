from typing import Dict, List

import numpy as np

from ..config import CameraConfig, DirectorConfig
from .base import Shot, labels_to_shots, runs, shots_to_labels
from .rules import rule_director, speaking_states
from .viterbi import viterbi_director


def direct(probs: Dict[str, np.ndarray], cameras: List[CameraConfig], avail: Dict[str, np.ndarray],
           fps: int, cfg: DirectorConfig) -> np.ndarray:
    """Return one camera id per master frame."""
    if cfg.method == "rules":
        return rule_director(probs, cameras, avail, fps, cfg)
    if cfg.method == "viterbi":
        return viterbi_director(probs, cameras, avail, fps, cfg)
    raise ValueError(f"Unknown director method '{cfg.method}' (choose: rules, viterbi)")


__all__ = ["direct", "Shot", "labels_to_shots", "shots_to_labels", "runs", "speaking_states"]
