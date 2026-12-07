"""Face crops in the exact geometry the TalkNet / Light-ASD / LR-ASD models were trained on."""
from __future__ import annotations

import cv2
import numpy as np

PAD_VALUE = 110
CROP_SCALE = 0.40


def crop_face(frame: np.ndarray, box: np.ndarray, crop_scale: float = CROP_SCALE) -> np.ndarray:
    """Return a 112x112 grayscale crop.

    Mirrors the demo code: a square of half-size ``s`` around the box centre, extended by
    ``crop_scale`` (more below the face to include the mouth/chin), resized to 224 and
    centre-cropped to 112. Out-of-frame pixels are filled with grey (110).
    """
    cx, cy = (box[0] + box[2]) / 2.0, (box[1] + box[3]) / 2.0
    s = max(box[2] - box[0], box[3] - box[1]) / 2.0
    y0, y1 = int(cy - s), int(cy + s * (1 + 2 * crop_scale))
    x0, x1 = int(cx - s * (1 + crop_scale)), int(cx + s * (1 + crop_scale))
    h, w = frame.shape[:2]
    pt, pb = max(0, -y0), max(0, y1 - h)
    pl, pr = max(0, -x0), max(0, x1 - w)
    roi = frame[max(0, y0):min(h, y1), max(0, x0):min(w, x1)]
    if pt or pb or pl or pr:
        roi = cv2.copyMakeBorder(roi, pt, pb, pl, pr, cv2.BORDER_CONSTANT, value=(PAD_VALUE,) * 3)
    if roi.size == 0:
        return np.full((112, 112), PAD_VALUE, np.uint8)
    face = cv2.resize(roi, (224, 224))
    gray = cv2.cvtColor(face, cv2.COLOR_BGR2GRAY)
    return gray[56:168, 56:168]
