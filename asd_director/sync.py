"""Audio-based synchronisation of cameras and microphones (GCC-PHAT cross-correlation)."""
from __future__ import annotations

import numpy as np
from scipy.signal import resample_poly


def estimate_offset(reference: np.ndarray, other: np.ndarray, sr: int,
                    max_seconds: float = 180.0, work_sr: int = 8000) -> tuple[float, float]:
    """Return (offset_seconds, confidence).

    Convention: ``master_time = other_time + offset``. A camera that started recording
    1.5 s after the reference therefore gets ``offset = +1.5``.
    """
    x = reference.astype(np.float64)
    y = other.astype(np.float64)
    if sr != work_sr:
        g = np.gcd(sr, work_sr)
        x = resample_poly(x, work_sr // g, sr // g)
        y = resample_poly(y, work_sr // g, sr // g)
    n_max = int(max_seconds * work_sr)
    x, y = x[:n_max], y[:n_max]
    x = x - x.mean()
    y = y - y.mean()
    n = 1
    while n < len(x) + len(y):
        n *= 2
    X = np.fft.rfft(x, n)
    Y = np.fft.rfft(y, n)
    R = X * np.conj(Y)
    R /= np.abs(R) + 1e-12  # PHAT weighting: robust to level and colour differences
    r = np.fft.irfft(R, n)
    lag = int(np.argmax(r))
    if lag > n // 2:
        lag -= n
    peak = r.max()
    confidence = float(peak / (np.sqrt(np.mean(r ** 2)) + 1e-12))
    return lag / float(work_sr), confidence
