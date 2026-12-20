"""Export the camera decisions as an edit: CMX3600 EDL, OpenTimelineIO (.otio) and CSV/JSON.

DaVinci Resolve imports both EDL and OTIO timelines (File > Import > Timeline).
"""
from __future__ import annotations

import csv
import json
import re
from pathlib import Path
from typing import Dict, List

from .config import CameraConfig, SessionConfig
from .director.base import Shot
from .media import seconds_to_tc

RECORD_START = 3600.0  # timelines conventionally start at 01:00:00:00


def reel_name(cam: CameraConfig) -> str:
    name = cam.reel or cam.id
    return (re.sub(r"[^A-Za-z0-9_]", "", name).upper() or "AX")[:8]


def _frames_tc(frames: int, fps: int) -> str:
    return seconds_to_tc(frames / fps, fps)


def source_in_frames(shot: Shot, offset_sec: float, fps: int) -> int:
    return shot.start - int(round(offset_sec * fps))


def write_edl(shots: List[Shot], cfg: SessionConfig, offsets: Dict[str, float], path: str | Path) -> str:
    fps = cfg.fps
    rec0 = int(RECORD_START * fps)
    lines = [f"TITLE: {cfg.name}", "FCM: NON-DROP FRAME", ""]
    for i, sh in enumerate(shots, 1):
        cam = cfg.camera(sh.camera)
        s_in = max(0, source_in_frames(sh, offsets[cam.id], fps))
        s_out = s_in + sh.length
        lines.append(f"{i:03d}  {reel_name(cam):<8} V     C        "
                     f"{_frames_tc(s_in, fps)} {_frames_tc(s_out, fps)} "
                     f"{_frames_tc(rec0 + sh.start, fps)} {_frames_tc(rec0 + sh.end, fps)}")
        lines.append(f"* FROM CLIP NAME: {Path(cam.file).name}")
        lines.append("")
    Path(path).write_text("\n".join(lines), encoding="utf-8")
    return str(path)


def _rt(value: float, fps: float) -> dict:
    return {"OTIO_SCHEMA": "RationalTime.1", "rate": float(fps), "value": float(value)}


def _tr(start: float, duration: float, fps: float) -> dict:
    return {"OTIO_SCHEMA": "TimeRange.1", "duration": _rt(duration, fps), "start_time": _rt(start, fps)}


def _clip(name: str, url: str, source_range: dict, available_range: dict | None) -> dict:
    return {"OTIO_SCHEMA": "Clip.2", "metadata": {}, "name": name, "source_range": source_range,
            "effects": [], "markers": [], "enabled": True, "color": None,
            "media_references": {"DEFAULT_MEDIA": {
                "OTIO_SCHEMA": "ExternalReference.1", "metadata": {}, "name": "",
                "available_range": available_range, "available_image_bounds": None, "target_url": url}},
            "active_media_reference_key": "DEFAULT_MEDIA"}


def _track(name: str, kind: str, children: list) -> dict:
    return {"OTIO_SCHEMA": "Track.1", "metadata": {}, "name": name, "source_range": None, "effects": [],
            "markers": [], "enabled": True, "color": None, "children": children, "kind": kind}


def write_otio(shots: List[Shot], cfg: SessionConfig, offsets: Dict[str, float], durations: Dict[str, float],
               n_frames: int, path: str | Path) -> str:
    """OpenTimelineIO timeline (otio_json), written directly as JSON: the opentimelineio package is not
    needed (it has no prebuilt wheels for the newest Python versions). Same structure as OTIO 0.18 writes."""
    fps = cfg.fps
    video = []
    for sh in shots:
        cam = cfg.camera(sh.camera)
        src = cfg.path(cam.file)
        s_in = max(0, source_in_frames(sh, offsets[cam.id], fps))
        video.append(_clip(cam.id, src.as_uri(), _tr(s_in, sh.length, fps),
                           _tr(0, int(durations[cam.id] * fps), fps)))
    master = cfg.path(cfg.master_audio)
    audio = [_clip("master", master.as_uri(), _tr(0, n_frames, fps), None)]
    timeline = {
        "OTIO_SCHEMA": "Timeline.1", "metadata": {}, "name": cfg.name,
        "global_start_time": _rt(RECORD_START * fps, fps),
        "tracks": {"OTIO_SCHEMA": "Stack.1", "metadata": {}, "name": "tracks", "source_range": None,
                   "effects": [], "markers": [], "enabled": True, "color": None,
                   "children": [_track("V1 asd-director", "Video", video), _track("A1 master", "Audio", audio)]},
    }
    Path(path).write_text(json.dumps(timeline, indent=4, ensure_ascii=False), encoding="utf-8")
    return str(path)


def write_shots_csv(shots: List[Shot], cfg: SessionConfig, offsets: Dict[str, float], path: str | Path) -> str:
    fps = cfg.fps
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["index", "camera", "start_frame", "end_frame", "start_sec", "end_sec",
                    "record_in", "source_in", "source_file"])
        for i, sh in enumerate(shots, 1):
            cam = cfg.camera(sh.camera)
            s_in = max(0, source_in_frames(sh, offsets[cam.id], fps))
            w.writerow([i, sh.camera, sh.start, sh.end, f"{sh.start / fps:.3f}", f"{sh.end / fps:.3f}",
                        _frames_tc(int(RECORD_START * fps) + sh.start, fps), _frames_tc(s_in, fps), cam.file])
    return str(path)


def write_json(obj, path: str | Path) -> str:
    Path(path).write_text(json.dumps(obj, indent=2, ensure_ascii=False, default=float), encoding="utf-8")
    return str(path)
