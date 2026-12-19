"""Session configuration (YAML) describing cameras, people, microphones and director settings."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

import yaml


@dataclass
class PersonSlot:
    """A person as seen by one camera. `x` is an optional horizontal region (0-1) of the frame."""
    id: str
    x: Optional[tuple[float, float]] = None


@dataclass
class CameraConfig:
    id: str
    file: str
    people: list[PersonSlot]
    shot: str = "closeup"            # closeup | wide | two-shot
    offset: Any = "auto"             # seconds (master_time = camera_time + offset) or "auto"
    reel: Optional[str] = None       # reel / clip name used in EDL export and reference matching
    asd: bool = True                 # run face analysis on this camera (off for views with tiny / profile faces)

    @property
    def person_ids(self) -> list[str]:
        return [p.id for p in self.people]


@dataclass
class DirectorConfig:
    method: str = "rules"            # rules | viterbi
    on_threshold: float = 0.6        # hysteresis: start of speech
    off_threshold: float = 0.4       # hysteresis: end of speech
    smooth_sec: float = 0.24         # moving-average window on speaking probabilities
    min_turn_sec: float = 0.8        # shorter speech bursts (backchannels like "mm-hm") do not trigger a cut
    min_shot_sec: float = 2.0        # no shot shorter than this
    overlap_to_wide: bool = True     # two or more simultaneous speakers -> wide shot
    silence_to_wide_sec: Optional[float] = 4.0  # long silence -> wide shot (None = hold)
    lead_sec: float = 0.0            # cut this much before the speech onset
    max_closeup_sec: Optional[float] = None     # insert a wide cutaway after a long monologue
    cutaway_sec: float = 3.0
    switch_cost_sec: float = 0.6     # viterbi only: confident speech needed to justify a cut
    wide_bias: float = 0.05          # viterbi only


@dataclass
class SessionConfig:
    root: Path
    name: str = "session"
    fps: int = 25
    master_audio: str = ""
    mics: dict[str, str] = field(default_factory=dict)
    mic_offsets: dict[str, Any] = field(default_factory=dict)
    cameras: list[CameraConfig] = field(default_factory=list)
    people: list[str] = field(default_factory=list)
    director: DirectorConfig = field(default_factory=DirectorConfig)
    face_detector: str = "yunet"
    analysis_height: int = 540
    asd_model: str = "lr_asd"
    asd_variant: str = "talkset"
    asd_fast: bool = True            # 3 temporal windows instead of 11 (about 4x faster on CPU)
    chunk_sec: float = 120.0         # cameras are analysed in chunks to bound memory
    visual_weight: float = 0.6       # fusion weight of the face-based score when mic tracks exist
    reference_timeline: Optional[str] = None
    reference_speech: Optional[str] = None

    def path(self, p: str) -> Path:
        q = Path(p).expanduser()
        return q if q.is_absolute() else (self.root / q).resolve()

    def camera(self, cam_id: str) -> CameraConfig:
        for c in self.cameras:
            if c.id == cam_id:
                return c
        raise KeyError(cam_id)


def _person(p: Any) -> PersonSlot:
    if isinstance(p, str):
        return PersonSlot(id=p)
    x = p.get("x")
    return PersonSlot(id=str(p["id"]), x=tuple(x) if x else None)


def load_config(path: str | Path) -> SessionConfig:
    path = Path(path).resolve()
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    audio = raw.get("audio", {}) or {}
    cams = []
    for c in raw.get("cameras", []):
        cams.append(CameraConfig(
            id=str(c["id"]), file=str(c["file"]), people=[_person(p) for p in c.get("people", [])],
            shot=str(c.get("shot", "closeup")), offset=c.get("offset", "auto"), reel=c.get("reel"),
            asd=bool(c.get("asd", True)),
        ))
    people = raw.get("people") or sorted({p.id for c in cams for p in c.people})
    d = DirectorConfig(**(raw.get("director", {}) or {}))
    analysis = raw.get("analysis", {}) or {}
    evaluation = raw.get("evaluation", {}) or {}
    mics, mic_offsets = {}, {}
    for pid, m in (audio.get("mics", {}) or {}).items():
        if isinstance(m, dict):
            mics[str(pid)] = str(m["file"])
            mic_offsets[str(pid)] = m.get("offset", "auto")
        else:
            mics[str(pid)] = str(m)
            mic_offsets[str(pid)] = "auto"
    cfg = SessionConfig(
        root=path.parent, name=str(raw.get("name", path.stem)), fps=int(raw.get("fps", 25)),
        master_audio=str(audio.get("master", cams[0].file if cams else "")), mics=mics, mic_offsets=mic_offsets,
        cameras=cams, people=list(people), director=d,
        face_detector=analysis.get("face_detector", "yunet"),
        analysis_height=int(analysis.get("height", 540)),
        asd_model=analysis.get("asd_model", "lr_asd"), asd_variant=analysis.get("asd_variant", "talkset"),
        asd_fast=bool(analysis.get("fast", True)), chunk_sec=float(analysis.get("chunk_sec", 120)),
        visual_weight=float(analysis.get("visual_weight", 0.6)),
        reference_timeline=evaluation.get("reference_timeline"),
        reference_speech=evaluation.get("reference_speech"),
    )
    if cfg.fps != 25:
        raise ValueError("Analysis fps must be 25: the ASD models were trained on 25 fps video.")
    return cfg
