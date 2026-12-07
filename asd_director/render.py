"""Rendering: the automatically edited program video and a 'director view' for demos and debugging."""
from __future__ import annotations

import subprocess
import tempfile
from pathlib import Path
from typing import Dict, List, Optional

import cv2
import numpy as np

from .config import SessionConfig
from .director.base import Shot
from .media import MediaInfo, iter_frames, probe

GREEN, RED, YELLOW, WHITE, GREY = (80, 200, 80), (60, 60, 220), (0, 215, 255), (240, 240, 240), (90, 90, 90)


def _run(cmd: List[str]) -> None:
    p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if p.returncode != 0:
        raise RuntimeError(p.stderr.decode(errors="ignore")[-2000:])


def render_program(shots: List[Shot], cfg: SessionConfig, offsets: Dict[str, float], out_path: str | Path,
                   size=(1280, 720), crf: int = 20) -> str:
    """Cut the cameras according to ``shots`` and lay the master audio under it (H.264 + AAC)."""
    fps = cfg.fps
    w, h = size
    vf = f"fps={fps},scale={w}:{h}:force_original_aspect_ratio=decrease,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2,setsar=1"
    with tempfile.TemporaryDirectory() as td:
        listing = Path(td) / "list.txt"
        with open(listing, "w") as f:
            for i, sh in enumerate(shots):
                cam = cfg.camera(sh.camera)
                src_start = max(0.0, sh.start / fps - offsets[cam.id])
                seg = Path(td) / f"seg_{i:05d}.mp4"
                _run(["ffmpeg", "-y", "-v", "error", "-ss", f"{src_start:.4f}", "-i", str(cfg.path(cam.file)),
                      "-frames:v", str(sh.length), "-vf", vf, "-an", "-c:v", "libx264", "-preset", "veryfast",
                      "-crf", str(crf), "-pix_fmt", "yuv420p", str(seg)])
                f.write(f"file '{seg}'\n")
        video = Path(td) / "video.mp4"
        _run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(listing), "-c", "copy", str(video)])
        total = shots[-1].end / fps if shots else 0
        _run(["ffmpeg", "-y", "-v", "error", "-i", str(video), "-i", str(cfg.path(cfg.master_audio)),
              "-map", "0:v:0", "-map", "1:a:0", "-t", f"{total:.3f}", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
              "-movflags", "+faststart", str(out_path)])
    return str(out_path)


class _CamReader:
    """Delivers the frame of one camera that corresponds to a master frame index."""

    def __init__(self, path: Path, offset: float, fps: int, size, info: MediaInfo):
        self.shift = int(round(offset * fps))   # master_frame = camera_frame + shift
        self.size = size
        self.it = iter_frames(path, fps=fps, height=size[1], info=info)
        self.cur = -1
        self.frame = None

    def get(self, master_t: int) -> np.ndarray:
        target = master_t - self.shift
        if target < 0:
            return np.zeros((self.size[1], self.size[0], 3), np.uint8)
        while self.cur < target:
            try:
                self.frame = next(self.it)
                self.cur += 1
            except StopIteration:
                return np.zeros((self.size[1], self.size[0], 3), np.uint8)
        f = self.frame
        if f.shape[1] != self.size[0] or f.shape[0] != self.size[1]:
            f = cv2.resize(f, self.size)
        return f


def render_director_view(cfg: SessionConfig, offsets: Dict[str, float], labels: np.ndarray,
                         camera_tracks: Dict[str, list], person_probs: Dict[str, np.ndarray],
                         out_path: str | Path, cell=(640, 360), max_frames: Optional[int] = None) -> str:
    """Grid of all cameras with face boxes (green = speaking) + the program feed + probability strip."""
    fps = cfg.fps
    cams = cfg.cameras
    cols = 2 if len(cams) <= 3 else 3
    n_cells = len(cams) + 1
    rows = int(np.ceil(n_cells / cols))
    cw, ch = cell
    strip_h = 30 + 26 * len(person_probs)
    W, H = cols * cw, rows * ch + strip_h
    n = len(labels) if max_frames is None else min(len(labels), max_frames)

    readers = {}
    for c in cams:
        info = probe(cfg.path(c.file))
        readers[c.id] = _CamReader(cfg.path(c.file), offsets[c.id], fps, (cw, ch), info)
    # per camera: frame -> list of (box_norm, prob, person)
    boxes_at: Dict[str, Dict[int, list]] = {c.id: {} for c in cams}
    for cid, tracks in camera_tracks.items():
        for t in tracks:
            for k, fr in enumerate(t["frames"]):
                boxes_at[cid].setdefault(int(fr), []).append((t["boxes"][k], t["scores"][k], t.get("person")))

    tmp_video = Path(out_path).with_suffix(".noaudio.mp4")
    writer = cv2.VideoWriter(str(tmp_video), cv2.VideoWriter_fourcc(*"mp4v"), fps, (W, H))
    people = list(person_probs)
    for t in range(n):
        canvas = np.zeros((H, W, 3), np.uint8)
        program = None
        for i, c in enumerate(cams):
            raw = readers[c.id].get(t)
            img = raw.copy()
            for box, p, person in boxes_at[c.id].get(t, []):
                x1, y1, x2, y2 = (np.array(box) * [cw, ch, cw, ch]).astype(int)
                col = GREY if person is None else (GREEN if p >= 0.5 else RED)
                cv2.rectangle(img, (x1, y1), (x2, y2), col, 2)
                tag = f"{person or '?'} {p:.2f}"
                ty = y1 - 6 if y1 > 44 else min(ch - 6, y2 + 18)
                cv2.putText(img, tag, (x1 + 2, ty), cv2.FONT_HERSHEY_SIMPLEX, 0.55, col, 2, cv2.LINE_AA)
            on_air = labels[t] == c.id
            if on_air:
                program = raw.copy()
                cv2.rectangle(img, (2, 2), (cw - 3, ch - 3), YELLOW, 6)
            cv2.putText(img, c.id + ("  ON AIR" if on_air else ""), (12, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.8,
                        YELLOW if on_air else WHITE, 2, cv2.LINE_AA)
            r, q = divmod(i, cols)
            canvas[r * ch:(r + 1) * ch, q * cw:(q + 1) * cw] = img
        r, q = divmod(len(cams), cols)
        if program is not None:
            canvas[r * ch:(r + 1) * ch, q * cw:(q + 1) * cw] = program
        cv2.putText(canvas, "PROGRAM", (q * cw + 12, r * ch + 28), cv2.FONT_HERSHEY_SIMPLEX, 0.8, YELLOW, 2, cv2.LINE_AA)
        # probability strip
        y0 = rows * ch + 22
        cv2.putText(canvas, f"t = {t / fps:7.2f} s", (12, y0 - 4), cv2.FONT_HERSHEY_SIMPLEX, 0.5, WHITE, 1, cv2.LINE_AA)
        for j, pid in enumerate(people):
            v = person_probs[pid][t] if t < len(person_probs[pid]) else 0.0
            v = 0.0 if v != v else float(v)
            yy = y0 + 10 + 26 * j
            cv2.putText(canvas, pid, (12, yy + 14), cv2.FONT_HERSHEY_SIMPLEX, 0.5, WHITE, 1, cv2.LINE_AA)
            cv2.rectangle(canvas, (90, yy), (90 + int(400 * v), yy + 18), GREEN if v >= 0.5 else RED, -1)
            cv2.rectangle(canvas, (90, yy), (490, yy + 18), GREY, 1)
        writer.write(canvas)
    writer.release()
    _run(["ffmpeg", "-y", "-v", "error", "-i", str(tmp_video), "-i", str(cfg.path(cfg.master_audio)),
          "-map", "0:v:0", "-map", "1:a:0", "-t", f"{n / fps:.3f}", "-c:v", "libx264", "-preset", "veryfast",
          "-crf", "23", "-pix_fmt", "yuv420p", "-c:a", "aac", "-movflags", "+faststart", str(out_path)])
    tmp_video.unlink(missing_ok=True)
    return str(out_path)
