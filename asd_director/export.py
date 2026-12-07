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


def write_otio(shots: List[Shot], cfg: SessionConfig, offsets: Dict[str, float], durations: Dict[str, float],
               n_frames: int, path: str | Path) -> str | None:
    try:
        import opentimelineio as otio
    except ImportError:  # optional dependency
        return None
    fps = cfg.fps
    RT, TR = otio.opentime.RationalTime, otio.opentime.TimeRange
    tl = otio.schema.Timeline(name=cfg.name, global_start_time=RT(RECORD_START * fps, fps))
    video = otio.schema.Track(name="V1 asd-director", kind=otio.schema.TrackKind.Video)
    for sh in shots:
        cam = cfg.camera(sh.camera)
        src = cfg.path(cam.file)
        ref = otio.schema.ExternalReference(
            target_url=src.as_uri(), available_range=TR(RT(0, fps), RT(int(durations[cam.id] * fps), fps)))
        s_in = max(0, source_in_frames(sh, offsets[cam.id], fps))
        video.append(otio.schema.Clip(name=f"{cam.id}", media_reference=ref,
                                      source_range=TR(RT(s_in, fps), RT(sh.length, fps))))
    audio = otio.schema.Track(name="A1 master", kind=otio.schema.TrackKind.Audio)
    master = cfg.path(cfg.master_audio)
    audio.append(otio.schema.Clip(
        name="master", media_reference=otio.schema.ExternalReference(target_url=master.as_uri()),
        source_range=TR(RT(0, fps), RT(n_frames, fps))))
    tl.tracks.append(video)
    tl.tracks.append(audio)
    otio.adapters.write_to_file(tl, str(path))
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
