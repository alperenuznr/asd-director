"""Face detectors behind one interface: detect(frame_bgr) -> (N, 5) [x1, y1, x2, y2, score]."""
from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np

WEIGHTS_DIR = Path(__file__).resolve().parents[2] / "weights"


class FaceDetector:
    name = "base"

    def detect(self, frame: np.ndarray) -> np.ndarray:  # pragma: no cover - interface
        raise NotImplementedError


class YuNetDetector(FaceDetector):
    """OpenCV YuNet (MIT licence, 230 KB ONNX). Fast on CPU, good on frontal and 3/4 faces."""

    name = "yunet"

    def __init__(self, model_path: str | Path | None = None, score_threshold: float = 0.7,
                 nms_threshold: float = 0.3, min_size: int = 16):
        model_path = Path(model_path or WEIGHTS_DIR / "face_detection_yunet_2023mar.onnx")
        if not model_path.exists():
            raise FileNotFoundError(f"YuNet model not found: {model_path}")
        self._model_path = str(model_path)
        self._thr, self._nms, self._min = score_threshold, nms_threshold, min_size
        self._det = None
        self._size = None

    def detect(self, frame: np.ndarray) -> np.ndarray:
        h, w = frame.shape[:2]
        if self._det is None:
            self._det = cv2.FaceDetectorYN.create(self._model_path, "", (w, h), self._thr, self._nms, 5000)
            self._size = (w, h)
        elif self._size != (w, h):
            self._det.setInputSize((w, h))
            self._size = (w, h)
        _, faces = self._det.detect(frame)
        if faces is None or len(faces) == 0:
            return np.zeros((0, 5), np.float32)
        x, y, bw, bh, score = faces[:, 0], faces[:, 1], faces[:, 2], faces[:, 3], faces[:, 14]
        boxes = np.stack([x, y, x + bw, y + bh, score], axis=1).astype(np.float32)
        keep = (np.minimum(bw, bh) >= self._min)
        boxes = boxes[keep]
        boxes[:, [0, 2]] = boxes[:, [0, 2]].clip(0, w - 1)
        boxes[:, [1, 3]] = boxes[:, [1, 3]].clip(0, h - 1)
        return boxes


class HaarDetector(FaceDetector):
    """Classic Viola-Jones cascade bundled with OpenCV. Offline fallback only (frontal faces)."""

    name = "haar"

    def __init__(self, min_size: int = 24):
        path = Path(cv2.data.haarcascades) / "haarcascade_frontalface_default.xml"
        self._cc = cv2.CascadeClassifier(str(path))
        self._min = min_size

    def detect(self, frame: np.ndarray) -> np.ndarray:
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        rects = self._cc.detectMultiScale(gray, 1.1, 5, minSize=(self._min, self._min))
        if len(rects) == 0:
            return np.zeros((0, 5), np.float32)
        r = np.asarray(rects, np.float32)
        return np.stack([r[:, 0], r[:, 1], r[:, 0] + r[:, 2], r[:, 1] + r[:, 3], np.ones(len(r))], 1).astype(np.float32)


def make_detector(name: str = "yunet", **kwargs) -> FaceDetector:
    name = name.lower()
    if name == "yunet":
        return YuNetDetector(**kwargs)
    if name == "haar":
        return HaarDetector(**kwargs)
    raise ValueError(f"Unknown face detector '{name}' (choose: yunet, haar)")
