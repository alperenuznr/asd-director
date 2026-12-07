"""Build a synthetic multi-camera session from one wide video of two people.

Used for testing without studio footage: the left and right halves become two "close-up"
cameras, each trimmed at a different start time so that audio sync is exercised too.
"""
from __future__ import annotations

import subprocess
from pathlib import Path

import yaml

from .media import probe


def make_synthetic_session(video: str | Path, out_dir: str | Path, left_trim: float = 0.4,
                           right_trim: float = 1.0, size=(1280, 720)) -> Path:
    video = Path(video).resolve()
    out = Path(out_dir).resolve()
    out.mkdir(parents=True, exist_ok=True)
    info = probe(video)
    w, h = size

    def run(args):
        subprocess.run(["ffmpeg", "-y", "-v", "error", *args], check=True)

    run(["-i", str(video), "-vf", f"scale={w}:{h},setsar=1", "-c:v", "libx264", "-preset", "veryfast",
         "-crf", "20", "-c:a", "aac", str(out / "wide.mp4")])
    run(["-ss", str(left_trim), "-i", str(video), "-vf", f"crop=iw/2:ih:0:0,scale={w}:{h},setsar=1",
         "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-c:a", "aac", str(out / "cam_left.mp4")])
    run(["-ss", str(right_trim), "-i", str(video), "-vf", f"crop=iw/2:ih:iw/2:0,scale={w}:{h},setsar=1",
         "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-c:a", "aac", str(out / "cam_right.mp4")])
    cfg = {
        "name": f"synthetic_{video.stem}",
        "fps": 25,
        "people": ["L", "R"],
        "audio": {"master": "wide.mp4"},
        "cameras": [
            {"id": "WIDE", "file": "wide.mp4", "shot": "wide", "offset": 0.0,
             "people": [{"id": "L", "x": [0.0, 0.5]}, {"id": "R", "x": [0.5, 1.0]}]},
            {"id": "CAM_L", "file": "cam_left.mp4", "shot": "closeup", "offset": "auto", "people": ["L"]},
            {"id": "CAM_R", "file": "cam_right.mp4", "shot": "closeup", "offset": "auto", "people": ["R"]},
        ],
        "director": {"method": "rules", "min_shot_sec": 2.0},
        "analysis": {"face_detector": "yunet", "height": 540, "asd_model": "lr_asd", "asd_variant": "talkset"},
        "_expected_offsets": {"CAM_L": left_trim, "CAM_R": right_trim, "source_duration": info.duration},
    }
    path = out / "session.yaml"
    path.write_text(yaml.safe_dump(cfg, sort_keys=False, allow_unicode=True), encoding="utf-8")
    return path
