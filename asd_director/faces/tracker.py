"""IoU-based face tracker with gap interpolation (same idea as the TalkNet / Light-ASD demos,
but frame-by-frame with Hungarian matching so that several faces are handled correctly)."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import List

import numpy as np
from scipy.optimize import linear_sum_assignment
from scipy.signal import medfilt


@dataclass
class Track:
    frames: np.ndarray          # (T,) int, consecutive frame indices (local to the analysed segment)
    boxes: np.ndarray           # (T, 4) float [x1, y1, x2, y2] in pixels of the analysed frames
    track_id: int = -1
    person: str | None = None
    scores: np.ndarray | None = None  # (T,) speaking probability filled by the ASD scorer
    meta: dict = field(default_factory=dict)

    @property
    def start(self) -> int:
        return int(self.frames[0])

    @property
    def end(self) -> int:  # exclusive
        return int(self.frames[-1]) + 1

    def __len__(self) -> int:
        return len(self.frames)

    def mean_size(self) -> float:
        return float(np.mean(np.maximum(self.boxes[:, 2] - self.boxes[:, 0], self.boxes[:, 3] - self.boxes[:, 1])))

    def mean_center_x(self) -> float:
        return float(np.mean((self.boxes[:, 0] + self.boxes[:, 2]) / 2))


def iou_matrix(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    if len(a) == 0 or len(b) == 0:
        return np.zeros((len(a), len(b)))
    x1 = np.maximum(a[:, None, 0], b[None, :, 0])
    y1 = np.maximum(a[:, None, 1], b[None, :, 1])
    x2 = np.minimum(a[:, None, 2], b[None, :, 2])
    y2 = np.minimum(a[:, None, 3], b[None, :, 3])
    inter = np.clip(x2 - x1, 0, None) * np.clip(y2 - y1, 0, None)
    area_a = (a[:, 2] - a[:, 0]) * (a[:, 3] - a[:, 1])
    area_b = (b[:, 2] - b[:, 0]) * (b[:, 3] - b[:, 1])
    return inter / (area_a[:, None] + area_b[None, :] - inter + 1e-9)


def track_faces(detections: List[np.ndarray], iou_threshold: float = 0.4, max_gap: int = 10,
                min_length: int = 10, min_face_size: float = 16.0) -> List[Track]:
    """Link per-frame detections into tracks.

    detections[i] is an (N_i, >=4) array of boxes for frame i.
    """
    active: list[dict] = []
    finished: list[dict] = []
    for f, dets in enumerate(detections):
        dets = np.asarray(dets, np.float32)
        dets = np.zeros((0, 4), np.float32) if dets.size == 0 else dets.reshape(len(dets), -1)[:, :4]
        # close tracks that have been missing for too long
        still = []
        for t in active:
            (finished if f - t["frames"][-1] > max_gap else still).append(t)
        active = still
        matched_dets = set()
        if active and len(dets):
            last = np.array([t["boxes"][-1] for t in active])
            iou = iou_matrix(last, dets)
            rows, cols = linear_sum_assignment(-iou)
            for r, c in zip(rows, cols):
                if iou[r, c] >= iou_threshold:
                    active[r]["frames"].append(f)
                    active[r]["boxes"].append(dets[c])
                    matched_dets.add(c)
        for j in range(len(dets)):
            if j not in matched_dets:
                active.append({"frames": [f], "boxes": [dets[j]]})
    finished.extend(active)

    tracks: list[Track] = []
    for t in finished:
        frames = np.asarray(t["frames"])
        boxes = np.asarray(t["boxes"], np.float64)
        if len(frames) < min_length:
            continue
        full = np.arange(frames[0], frames[-1] + 1)
        interp = np.stack([np.interp(full, frames, boxes[:, k]) for k in range(4)], axis=1)
        trk = Track(frames=full, boxes=interp)
        if trk.mean_size() < min_face_size:
            continue
        tracks.append(trk)
    tracks.sort(key=lambda t: (t.start, t.mean_center_x()))
    for i, t in enumerate(tracks):
        t.track_id = i
    return tracks


def smooth_boxes(boxes: np.ndarray, kernel: int = 13) -> np.ndarray:
    """Median-filter box centre and size (as in the TalkNet crop step) to steady the face crop."""
    if len(boxes) < 3:
        return boxes.copy()
    k = min(kernel, len(boxes) if len(boxes) % 2 == 1 else len(boxes) - 1)
    cx = medfilt((boxes[:, 0] + boxes[:, 2]) / 2, k)
    cy = medfilt((boxes[:, 1] + boxes[:, 3]) / 2, k)
    s = medfilt(np.maximum(boxes[:, 2] - boxes[:, 0], boxes[:, 3] - boxes[:, 1]) / 2, k)
    return np.stack([cx - s, cy - s, cx + s, cy + s], axis=1)
