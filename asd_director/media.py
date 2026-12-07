"""Thin wrappers around ffmpeg / ffprobe for probing, audio extraction and frame reading."""
from __future__ import annotations

import json
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Iterator, Optional, Tuple

import numpy as np
from scipy.io import wavfile


@dataclass
class MediaInfo:
    path: str
    duration: float
    width: int = 0
    height: int = 0
    fps: float = 0.0
    has_video: bool = False
    has_audio: bool = False


def _run(cmd: list[str]) -> None:
    proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if proc.returncode != 0:
        raise RuntimeError(f"Command failed: {' '.join(cmd)}\n{proc.stderr.decode(errors='ignore')}")


def _rate(s: str) -> float:
    if not s or s == "0/0":
        return 0.0
    if "/" in s:
        n, d = s.split("/", 1)
        return float(n) / float(d) if float(d) else 0.0
    return float(s)


def probe(path: str | Path) -> MediaInfo:
    """Return duration, size, fps and stream flags of a media file."""
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(path)],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True,
    ).stdout
    data = json.loads(out)
    info = MediaInfo(path=str(path), duration=float(data.get("format", {}).get("duration", 0.0)))
    for st in data.get("streams", []):
        if st.get("codec_type") == "video" and not info.has_video:
            info.has_video = True
            info.width, info.height = int(st["width"]), int(st["height"])
            info.fps = _rate(st.get("avg_frame_rate") or st.get("r_frame_rate", "0/0")) or _rate(st.get("r_frame_rate", "0/0"))
            if st.get("duration"):
                info.duration = max(info.duration, float(st["duration"]))
        elif st.get("codec_type") == "audio":
            info.has_audio = True
    return info


def extract_audio(src: str | Path, dst: str | Path, sr: int = 16000,
                  start: Optional[float] = None, duration: Optional[float] = None) -> str:
    """Decode the first audio stream of `src` to mono 16-bit PCM WAV."""
    cmd = ["ffmpeg", "-y", "-v", "error"]
    if start is not None:
        cmd += ["-ss", f"{start:.3f}"]
    cmd += ["-i", str(src)]
    if duration is not None:
        cmd += ["-t", f"{duration:.3f}"]
    cmd += ["-vn", "-ac", "1", "-ar", str(sr), "-acodec", "pcm_s16le", str(dst)]
    _run(cmd)
    return str(dst)


def read_wav(path: str | Path) -> Tuple[int, np.ndarray]:
    """Read a WAV file as (sample_rate, mono int16 array)."""
    sr, x = wavfile.read(str(path))
    if x.ndim > 1:
        x = x.mean(axis=1)
    if x.dtype != np.int16:
        x = x.astype(np.float64)
        peak = np.abs(x).max() or 1.0
        if peak <= 1.0:
            x = x * 32767.0
        x = np.clip(x, -32768, 32767).astype(np.int16)
    return int(sr), x


def scaled_size(width: int, height: int, target_h: Optional[int]) -> Tuple[int, int]:
    if not target_h or target_h >= height:
        return width - width % 2, height - height % 2
    w = int(round(width * target_h / height / 2.0)) * 2
    return w, target_h - target_h % 2


def iter_frames(path: str | Path, fps: float = 25.0, height: Optional[int] = None,
                start: float = 0.0, duration: Optional[float] = None,
                info: Optional[MediaInfo] = None) -> Iterator[np.ndarray]:
    """Yield BGR frames resampled to `fps` (and optionally downscaled) through an ffmpeg pipe."""
    info = info or probe(path)
    w, h = scaled_size(info.width, info.height, height)
    cmd = ["ffmpeg", "-v", "error"]
    if start > 0:
        cmd += ["-ss", f"{start:.3f}"]
    cmd += ["-i", str(path)]
    if duration is not None:
        cmd += ["-t", f"{duration:.3f}"]
    cmd += ["-vf", f"fps={fps},scale={w}:{h}", "-f", "rawvideo", "-pix_fmt", "bgr24", "-an", "-"]
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, bufsize=10 ** 8)
    frame_bytes = w * h * 3
    try:
        while True:
            buf = proc.stdout.read(frame_bytes)
            if len(buf) < frame_bytes:
                break
            yield np.frombuffer(buf, np.uint8).reshape(h, w, 3)
    finally:
        proc.stdout.close()
        proc.terminate()
        proc.wait()


def seconds_to_tc(seconds: float, fps: int) -> str:
    """Non-drop-frame SMPTE timecode string."""
    total = int(round(seconds * fps))
    f = total % fps
    s = (total // fps) % 60
    m = (total // (fps * 60)) % 60
    h = total // (fps * 3600)
    return f"{h:02d}:{m:02d}:{s:02d}:{f:02d}"


def tc_to_frames(tc: str, fps: int) -> int:
    h, m, s, f = [int(p) for p in tc.replace(";", ":").split(":")]
    return ((h * 60 + m) * 60 + s) * fps + f
