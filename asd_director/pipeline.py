"""End-to-end pipeline: sync -> faces -> tracks -> ASD -> people -> director -> exports."""
from __future__ import annotations

import pickle
import time
from pathlib import Path
from typing import Callable, Dict, List

import numpy as np

from .asd import ACCURATE_DURATIONS, FAST_DURATIONS, ASDScorer
from .audio_activity import frame_db, mic_activity
from .config import SessionConfig
from .director import direct, labels_to_shots
from .export import write_edl, write_json, write_otio, write_shots_csv
from .faces import crop_face, make_detector, smooth_boxes, track_faces
from .faces.tracker import Track
from .mapping import assign_tracks
from .media import extract_audio, iter_frames, probe, read_wav, scaled_size
from .sync import estimate_offset

SR = 16000
CACHE_VERSION = 1


def _log_default(msg: str) -> None:
    print(f"[asd-director] {msg}", flush=True)


class Session:
    """Holds paths and cached intermediate results for one configured recording session."""

    def __init__(self, cfg: SessionConfig, out_dir: str | Path, log: Callable[[str], None] = _log_default):
        self.cfg = cfg
        self.out = Path(out_dir)
        self.work = self.out / "work"
        self.work.mkdir(parents=True, exist_ok=True)
        self.log = log
        self.master_wav = self.work / "master.wav"
        self.offsets: Dict[str, float] = {}
        self.sync_conf: Dict[str, float] = {}
        self.durations: Dict[str, float] = {}

    # ------------------------------------------------------------------ audio & sync
    def prepare_audio(self) -> tuple[np.ndarray, int]:
        if not self.master_wav.exists():
            extract_audio(self.cfg.path(self.cfg.master_audio), self.master_wav, SR)
        _, audio = read_wav(self.master_wav)
        n = int(len(audio) / SR * self.cfg.fps)
        return audio, n

    def synchronise(self, master: np.ndarray) -> None:
        for cam in self.cfg.cameras:
            info = probe(self.cfg.path(cam.file))
            self.durations[cam.id] = info.duration
            if cam.offset != "auto":
                self.offsets[cam.id] = float(cam.offset)
                continue
            if not info.has_audio:
                raise ValueError(f"Camera {cam.id} has no audio track; set its offset in the config.")
            wav = self.work / f"cam_{cam.id}.wav"
            if not wav.exists():
                extract_audio(self.cfg.path(cam.file), wav, SR)
            _, a = read_wav(wav)
            off, conf = estimate_offset(master, a, SR)
            self.offsets[cam.id], self.sync_conf[cam.id] = round(off, 4), round(conf, 1)
            self.log(f"sync {cam.id}: offset {off:+.3f} s (peak/rms {conf:.1f})")

    def mic_probs(self, master: np.ndarray, n: int) -> Dict[str, np.ndarray]:
        if not self.cfg.mics:
            return {}
        levels = {}
        for pid, f in self.cfg.mics.items():
            wav = self.work / f"mic_{pid}.wav"
            if not wav.exists():
                extract_audio(self.cfg.path(f), wav, SR)
            _, a = read_wav(wav)
            off = self.cfg.mic_offsets.get(pid, "auto")
            if off == "auto":
                off, conf = estimate_offset(master, a, SR)
                self.log(f"sync mic {pid}: offset {off:+.3f} s (peak/rms {conf:.1f})")
            shift = int(round(float(off) * SR))
            aligned = np.zeros(len(master), np.int16)
            src0, dst0 = max(0, -shift), max(0, shift)
            m = min(len(a) - src0, len(master) - dst0)
            if m > 0:
                aligned[dst0:dst0 + m] = a[src0:src0 + m]
            levels[pid] = frame_db(aligned, SR, self.cfg.fps, n)
        return mic_activity(levels)

    # ------------------------------------------------------------------ per-camera analysis
    def detect_faces(self, cam, detector, detect_every: int = 1) -> tuple:
        """Face detection, tracking and person assignment per chunk of one camera.

        Does not depend on the ASD model, so it is cached on its own (``faces_<cam>.pkl``): several
        ASD models can then be compared on exactly the same face tracks.
        """
        cfg, fps = self.cfg, self.cfg.fps
        path = cfg.path(cam.file)
        info = probe(path)
        w, h = scaled_size(info.width, info.height, cfg.analysis_height)
        chunk = cfg.chunk_sec
        fcache = self.work / f"faces_{cam.id}.pkl"
        key = (cfg.analysis_height, detect_every, detector.name, tuple(cam.person_ids), chunk)
        cached = {}
        if fcache.exists():
            data = pickle.loads(fcache.read_bytes())
            if data.get("key") == key:
                cached = data["chunks"]
        chunks, changed, start, t0 = {}, False, 0.0, time.time()
        while start < info.duration - 0.2:
            dur = min(chunk, info.duration - start)
            ck = round(start, 3)
            if ck in cached:
                chunks[ck] = cached[ck]
            else:
                dets = []
                for i, frame in enumerate(iter_frames(path, fps, cfg.analysis_height, start, dur, info)):
                    dets.append(detector.detect(frame) if i % detect_every == 0 else np.zeros((0, 5), np.float32))
                tracks = track_faces(dets, max_gap=max(10, 2 * detect_every))
                chunks[ck] = [{"frames": t.frames, "boxes": t.boxes, "person": t.person}
                              for t in assign_tracks(tracks, cam, w)]
                changed = True
            start += chunk
        if changed:
            fcache.write_bytes(pickle.dumps({"key": key, "chunks": chunks}))
            self.log(f"{cam.id}: faces detected and tracked in {time.time() - t0:.1f} s")
        return chunks, info, (w, h)

    def audio_signature(self) -> str:
        """Identifies the master audio the ASD scores were computed with (a new mix invalidates them)."""
        p = self.cfg.path(self.cfg.master_audio)
        st = p.stat() if p.exists() else None
        return f"{self.cfg.master_audio}:{st.st_size if st else 0}:{int(st.st_mtime) if st else 0}"

    def analyse_camera(self, cam, master: np.ndarray, n_master: int, scorer: ASDScorer, detector,
                       detect_every: int = 1) -> List[dict]:
        cfg, fps = self.cfg, self.cfg.fps
        if not cam.asd:
            return []
        cache = self.work / f"tracks_{cam.id}.pkl"
        audio = self.audio_signature()
        if cache.exists():
            data = pickle.loads(cache.read_bytes())
            if data.get("version") == CACHE_VERSION and data.get("scorer") == scorer.name and data.get("audio") == audio:
                return data["tracks"]
        chunks, info, (w, h) = self.detect_faces(cam, detector, detect_every)
        path = cfg.path(cam.file)
        shift = int(round(self.offsets[cam.id] * fps))
        out: List[dict] = []
        t0 = time.time()
        for ck in sorted(chunks):
            assigned = [Track(frames=np.asarray(t["frames"]), boxes=np.asarray(t["boxes"]), person=t["person"])
                        for t in chunks[ck]]
            if not assigned:
                continue
            start, base = float(ck), int(round(float(ck) * fps))
            dur = min(cfg.chunk_sec, info.duration - start)
            # crops in the ASD training geometry for the assigned tracks only
            smoothed = [smooth_boxes(t.boxes) for t in assigned]
            crops = [np.zeros((len(t), 112, 112), np.uint8) for t in assigned]
            by_frame: Dict[int, list] = {}
            for ti, t in enumerate(assigned):
                for k, f in enumerate(t.frames):
                    by_frame.setdefault(int(f), []).append((ti, k))
            for i, frame in enumerate(iter_frames(path, fps, cfg.analysis_height, start, dur, info)):
                for ti, k in by_frame.get(i, []):
                    crops[ti][k] = crop_face(frame, smoothed[ti][k])
            # ASD per track with the master audio of the same moment
            for ti, t in enumerate(assigned):
                m0 = base + t.start + shift
                s0, s1 = int(m0 / fps * SR), int((m0 + len(t)) / fps * SR)
                seg = np.zeros(max(0, s1 - s0), np.int16)
                a0, a1 = max(0, s0), min(len(master), s1)
                if a1 > a0:
                    seg[a0 - s0:a1 - s0] = master[a0:a1]
                t.scores = scorer.score_track(crops[ti], seg, SR)
                out.append({
                    "frames": (t.frames + base + shift).astype(np.int32),
                    "boxes": (t.boxes / np.array([w, h, w, h])).astype(np.float32),
                    "scores": t.scores.astype(np.float32),
                    "person": t.person,
                })
        self.log(f"{cam.id}: {len(out)} face tracks assigned in {time.time() - t0:.1f} s")
        cache.write_bytes(pickle.dumps({"version": CACHE_VERSION, "scorer": scorer.name, "audio": audio, "tracks": out}))
        return out


# ---------------------------------------------------------------------- top-level steps

def analyse(cfg: SessionConfig, out_dir: str | Path, log: Callable[[str], None] = _log_default,
            detect_every: int = 1) -> dict:
    s = Session(cfg, out_dir, log)
    master, n = s.prepare_audio()
    s.synchronise(master)
    scorer = ASDScorer(cfg.asd_model, cfg.asd_variant,
                       durations=FAST_DURATIONS if cfg.asd_fast else ACCURATE_DURATIONS)
    detector = make_detector(cfg.face_detector)
    log(f"ASD model {scorer.name} on {scorer.device}; face detector {detector.name}")
    camera_tracks = {c.id: s.analyse_camera(c, master, n, scorer, detector, detect_every) for c in cfg.cameras}

    visual: Dict[str, np.ndarray] = {}
    for p in cfg.people:
        series = [person_score_series_from_dicts(camera_tracks[c.id], p, n) for c in cfg.cameras]
        stack = np.vstack(series)
        seen = ~np.all(np.isnan(stack), axis=0)
        visual[p] = np.full(n, np.nan)
        visual[p][seen] = np.nanmax(stack[:, seen], axis=0)
    mics = s.mic_probs(master, n)
    probs = fuse(visual, mics, cfg.visual_weight)
    avail = {}
    for c in cfg.cameras:
        shift = int(round(s.offsets[c.id] * cfg.fps))
        cam_n = int(s.durations[c.id] * cfg.fps)
        t = np.arange(n)
        avail[c.id] = (t - shift >= 0) & (t - shift < cam_n)
    result = {"n_frames": n, "offsets": s.offsets, "sync_confidence": s.sync_conf, "durations": s.durations,
              "camera_tracks": camera_tracks, "visual": visual, "mics": mics, "probs": probs, "avail": avail,
              "asd_model": scorer.name}
    (Path(out_dir) / "work" / "analysis.pkl").write_bytes(pickle.dumps(result))
    return result


def person_score_series_from_dicts(tracks: List[dict], person: str, n: int) -> np.ndarray:
    out = np.full(n, np.nan)
    for t in tracks:
        if t["person"] != person:
            continue
        idx = t["frames"]
        ok = (idx >= 0) & (idx < n)
        cur = out[idx[ok]]
        out[idx[ok]] = np.where(np.isnan(cur), t["scores"][ok], np.maximum(cur, t["scores"][ok]))
    return out


def fuse(visual: Dict[str, np.ndarray], mics: Dict[str, np.ndarray], visual_weight: float) -> Dict[str, np.ndarray]:
    out = {}
    for p, v in visual.items():
        if p in mics:
            m = mics[p][:len(v)]
            out[p] = np.where(np.isnan(v), m, visual_weight * v + (1 - visual_weight) * m)
        else:
            out[p] = np.nan_to_num(v, nan=0.0)
    return out


def load_analysis(out_dir: str | Path) -> dict:
    return pickle.loads((Path(out_dir) / "work" / "analysis.pkl").read_bytes())


def decide_and_export(cfg: SessionConfig, out_dir: str | Path, analysis: dict,
                      log: Callable[[str], None] = _log_default) -> dict:
    out = Path(out_dir)
    labels = direct(analysis["probs"], cfg.cameras, analysis["avail"], cfg.fps, cfg.director)
    shots = labels_to_shots(labels)
    offsets = analysis["offsets"]
    files = {
        "edl": write_edl(shots, cfg, offsets, out / "timeline.edl"),
        "otio": write_otio(shots, cfg, offsets, analysis["durations"], analysis["n_frames"], out / "timeline.otio"),
        "shots_csv": write_shots_csv(shots, cfg, offsets, out / "shots.csv"),
    }
    np.save(out / "work" / "labels.npy", labels.astype(str))
    _write_probs_csv(analysis, cfg.fps, out / "speaker_probs.csv")
    minutes = analysis["n_frames"] / cfg.fps / 60
    lens = np.array([s.length for s in shots]) / cfg.fps
    report = {
        "session": cfg.name, "asd_model": analysis["asd_model"], "director": vars(cfg.director),
        "duration_sec": round(analysis["n_frames"] / cfg.fps, 2), "offsets_sec": offsets,
        "sync_confidence": analysis.get("sync_confidence", {}),
        "tracks_per_camera": {k: len(v) for k, v in analysis["camera_tracks"].items()},
        "shots": len(shots), "cuts_per_min": round((len(shots) - 1) / minutes, 2) if minutes else 0,
        "mean_shot_sec": round(float(lens.mean()), 2) if len(lens) else 0,
        "screen_time_sec": {c.id: round(float(lens[[s.camera == c.id for s in shots]].sum()), 1) for c in cfg.cameras},
        "files": files,
    }
    if cfg.reference_timeline or cfg.reference_speech:
        from .evaluate import asd_metrics, load_reference_timeline, load_speech_labels, timeline_metrics
        if cfg.reference_timeline:
            ref = load_reference_timeline(cfg.path(cfg.reference_timeline), cfg, analysis["n_frames"])
            report["evaluation_timeline"] = timeline_metrics(labels, ref, cfg.fps)
        if cfg.reference_speech:
            truth = load_speech_labels(cfg.path(cfg.reference_speech), cfg.people, cfg.fps, analysis["n_frames"])
            report["evaluation_asd"] = asd_metrics(analysis["probs"], truth)
    write_json(report, out / "report.json")
    log(f"{len(shots)} shots, {report['cuts_per_min']} cuts/min -> {out}")
    return {"labels": labels, "shots": shots, "report": report}


def _write_probs_csv(analysis: dict, fps: int, path: Path) -> None:
    people = list(analysis["probs"])
    with open(path, "w", encoding="utf-8") as f:
        f.write("frame,time_sec," + ",".join(f"{p}_final" for p in people) + "," +
                ",".join(f"{p}_visual" for p in people) + "\n")
        for t in range(analysis["n_frames"]):
            vals = [f"{analysis['probs'][p][t]:.3f}" for p in people]
            vis = [("" if np.isnan(analysis["visual"][p][t]) else f"{analysis['visual'][p][t]:.3f}") for p in people]
            f.write(f"{t},{t / fps:.2f}," + ",".join(vals) + "," + ",".join(vis) + "\n")
