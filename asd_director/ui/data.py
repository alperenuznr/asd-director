"""Session data for the desk interface: discovery, packed series, re-directing with new settings, metrics."""
from __future__ import annotations

import base64
import subprocess
import threading
import time
from dataclasses import asdict, replace
from pathlib import Path
from typing import Callable, Dict, List, Optional

import numpy as np
import yaml

from ..config import DirectorConfig, SessionConfig, load_config
from ..director import direct, labels_to_shots, runs
from ..director.base import moving_average
from ..evaluate import asd_metrics, load_speech_labels, speaker_coverage, timeline_metrics
from ..media import probe
from ..pipeline import analyse, decide_and_export, fuse, load_analysis

PERSON_COLORS = ["#7FB2FF", "#F2C675", "#46B98C", "#FF8B8E", "#C3A6FF", "#7FD1FF"]
WIDE_COLOR = "#9A9A9A"


def _b64(arr: np.ndarray) -> str:
    return base64.b64encode(np.ascontiguousarray(arr).tobytes()).decode("ascii")


def _q8(x: np.ndarray) -> str:
    """Probabilities 0-1 (NaN = not visible) -> uint8 0-250, 255 for NaN, base64."""
    x = np.asarray(x, dtype=float)
    q = np.where(np.isnan(x), 255, np.clip(np.round(np.nan_to_num(x) * 250), 0, 250)).astype(np.uint8)
    return _b64(q)


class SessionData:
    """One session folder: session.yaml (+ out/ with the analysis once it has run)."""

    def __init__(self, folder: Path):
        self.folder = folder
        self.id = folder.name
        self.yaml_path = folder / "session.yaml"
        self.out = folder / "out"
        self.raw = yaml.safe_load(self.yaml_path.read_text(encoding="utf-8")) or {}
        self.cfg: SessionConfig = load_config(self.yaml_path)
        self._analysis: Optional[dict] = None
        self._truth: Optional[Dict[str, np.ndarray]] = None
        self._oracle: Optional[np.ndarray] = None
        self._bench: Optional[list] = None
        self._probe: Dict[str, dict] = {}
        self.lock = threading.Lock()

    # ------------------------------------------------------------------ basics
    @property
    def analysed(self) -> bool:
        return (self.out / "work" / "analysis.pkl").exists()

    def analysis(self) -> dict:
        if self._analysis is None:
            self._analysis = load_analysis(self.out)
        return self._analysis

    def reset_cache(self) -> None:
        self._analysis = self._truth = self._oracle = self._bench = None

    def colors(self) -> Dict[str, str]:
        return {p: PERSON_COLORS[i % len(PERSON_COLORS)] for i, p in enumerate(self.cfg.people)}

    def camera_info(self, cam_id: str) -> dict:
        if cam_id not in self._probe:
            path = self.cfg.path(self.cfg.camera(cam_id).file)
            try:
                info = probe(path)
                self._probe[cam_id] = {"width": info.width, "height": info.height, "duration": info.duration}
            except (OSError, subprocess.CalledProcessError, ValueError):
                # no ffprobe on this machine (the desk itself does not need ffmpeg): ask OpenCV instead
                import cv2
                cap = cv2.VideoCapture(str(path))
                fps = cap.get(cv2.CAP_PROP_FPS) or self.cfg.fps
                self._probe[cam_id] = {"width": int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)),
                                       "height": int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT)),
                                       "duration": float(cap.get(cv2.CAP_PROP_FRAME_COUNT) / fps) if fps else 0.0}
                cap.release()
        return self._probe[cam_id]

    def n_frames(self) -> int:
        if self.analysed:
            return int(self.analysis()["n_frames"])
        dur = min(self.camera_info(c.id)["duration"] for c in self.cfg.cameras)
        return int(dur * self.cfg.fps)

    def truth(self) -> Optional[Dict[str, np.ndarray]]:
        if self._truth is None and self.cfg.reference_speech:
            self._truth = load_speech_labels(self.cfg.path(self.cfg.reference_speech), self.cfg.people,
                                             self.cfg.fps, self.n_frames())
        return self._truth

    # ------------------------------------------------------------------ summaries for the client
    def summary(self) -> dict:
        src = self.raw.get("source", {}) or {}
        return {
            "id": self.id, "name": self.cfg.name, "analysed": self.analysed,
            "duration": round(self.n_frames() / self.cfg.fps, 2) if self.analysed else None,
            "cameras": len(self.cfg.cameras), "people": len(self.cfg.people),
            "has_truth": bool(self.cfg.reference_speech), "source": src,
        }

    def meta(self) -> dict:
        colors = self.colors()
        info = self.raw.get("person_info", {}) or {}
        cams = []
        for c in self.cfg.cameras:
            ci = self.camera_info(c.id)
            color = colors[c.people[0].id] if c.shot == "closeup" and c.people else WIDE_COLOR
            cams.append({"id": c.id, "shot": c.shot, "people": c.person_ids, "color": color,
                         "url": f"/media/{self.id}/{c.file}", "offset": float(c.offset) if c.offset != "auto" else 0.0,
                         **ci})
        people = [{"id": p, "color": colors[p], "role": (info.get(p) or {}).get("role", ""),
                   "mic": p in self.cfg.mics} for p in self.cfg.people]
        a = self.analysis() if self.analysed else None
        if a:
            for cam in cams:
                cam["offset"] = float(a["offsets"].get(cam["id"], cam["offset"]))
        return {
            **self.summary(), "fps": self.cfg.fps, "n_frames": self.n_frames(),
            "master_audio": f"/media/{self.id}/{self.cfg.master_audio}",
            "cameras": cams, "people": people,
            "director": asdict(self.cfg.director), "visual_weight": self.cfg.visual_weight,
            "asd_model": a["asd_model"] if a else f"{self.cfg.asd_model}_{self.cfg.asd_variant}",
            "all_mics": bool(self.cfg.mics) and all(p in self.cfg.mics for p in self.cfg.people),
        }

    def series(self) -> dict:
        a = self.analysis()
        n = int(a["n_frames"])
        out = {"n": n, "fps": self.cfg.fps, "visual": {}, "mic": {}, "fused": {}, "truth": {}, "avail": {}}
        for p in self.cfg.people:
            out["visual"][p] = _q8(a["visual"][p][:n])
            if p in a["mics"]:
                out["mic"][p] = _q8(a["mics"][p][:n])
            out["fused"][p] = _q8(a["probs"][p][:n])
        t = self.truth()
        if t:
            for p, y in t.items():
                out["truth"][p] = [[int(s), int(e)] for v, s, e in runs(list(y)) if v]
        for cid, av in a["avail"].items():
            out["avail"][cid] = [[int(s), int(e)] for v, s, e in runs(list(av)) if v]
        return out

    def faces(self, cam_id: str) -> dict:
        """Face tracks of one camera: per track the person, first master frame and int16 boxes/scores."""
        tracks = []
        for t in self.analysis()["camera_tracks"].get(cam_id, []):
            frames = np.asarray(t["frames"], np.int64)
            if len(frames) == 0:
                continue
            boxes = np.clip(np.round(np.asarray(t["boxes"]) * 1000), -32000, 32000).astype(np.int16)
            scores = np.clip(np.round(np.asarray(t["scores"]) * 1000), 0, 1000).astype(np.int16)
            contiguous = bool(np.all(np.diff(frames) == 1))
            tracks.append({"person": t["person"], "f0": int(frames[0]), "len": int(len(frames)),
                           "frames": None if contiguous else _b64(frames.astype(np.int32)),
                           "boxes": _b64(boxes), "scores": _b64(scores)})
        return {"camera": cam_id, "tracks": tracks}

    # ------------------------------------------------------------------ directing
    def probs_for(self, source: str, visual_weight: float) -> Dict[str, np.ndarray]:
        a = self.analysis()
        if source == "visual":
            return {p: np.nan_to_num(v, nan=0.0) for p, v in a["visual"].items()}
        if source == "mic":
            return {p: a["mics"].get(p, np.zeros(a["n_frames"])) for p in self.cfg.people}
        if source == "truth":
            return {p: y.astype(float) for p, y in (self.truth() or {}).items()}
        return fuse(a["visual"], a["mics"], visual_weight)

    def oracle(self) -> Optional[np.ndarray]:
        """Reference edit: the default rule director applied to the true speech labels."""
        if self._oracle is None and self.truth():
            a = self.analysis()
            self._oracle = direct(self.probs_for("truth", 1.0), self.cfg.cameras, a["avail"], self.cfg.fps,
                                  DirectorConfig())
        return self._oracle

    def director_config(self, params: dict) -> DirectorConfig:
        allowed = set(asdict(self.cfg.director))
        d = replace(self.cfg.director, **{k: v for k, v in params.items() if k in allowed})
        if d.silence_to_wide_sec is not None and d.silence_to_wide_sec <= 0:
            d.silence_to_wide_sec = None
        if d.max_closeup_sec is not None and d.max_closeup_sec <= 0:
            d.max_closeup_sec = None
        return d

    def shots_payload(self, labels: np.ndarray, probs: Dict[str, np.ndarray], dcfg: DirectorConfig) -> list:
        fps = self.cfg.fps
        smooth = {p: moving_average(np.nan_to_num(v, nan=0.0), max(1, int(round(dcfg.smooth_sec * fps))))
                  for p, v in probs.items()}
        cams = {c.id: c for c in self.cfg.cameras}
        out = []
        for sh in labels_to_shots(labels):
            a, b = sh.start, min(sh.end, sh.start + int(2 * fps))
            speaking = [p for p in self.cfg.people if len(smooth[p][a:b]) and smooth[p][a:b].mean() >= dcfg.off_threshold]
            cam = cams.get(sh.camera)
            if not speaking:
                reason = "no one speaking"
            elif len(speaking) > 1:
                reason = "overlap: " + " + ".join(speaking)
            else:
                reason = f"{speaking[0]} speaking"
            out.append({"camera": sh.camera, "start": int(sh.start), "end": int(sh.end),
                        "people": cam.person_ids if cam else [], "speaking": speaking, "reason": reason})
        return out

    def run_director(self, params: dict, source: str = "fused", visual_weight: Optional[float] = None) -> dict:
        a = self.analysis()
        vw = self.cfg.visual_weight if visual_weight is None else float(visual_weight)
        dcfg = self.director_config(params)
        probs = self.probs_for(source, vw)
        t0 = time.time()
        labels = direct(probs, self.cfg.cameras, a["avail"], self.cfg.fps, dcfg)
        res = {"shots": self.shots_payload(labels, probs, dcfg), "director": asdict(dcfg), "source": source,
               "visual_weight": vw, "elapsed_ms": round((time.time() - t0) * 1000, 1)}
        minutes = a["n_frames"] / self.cfg.fps / 60
        lens = np.array([s["end"] - s["start"] for s in res["shots"]]) / self.cfg.fps
        res["stats"] = {"shots": len(res["shots"]), "cuts_per_min": round((len(lens) - 1) / minutes, 2),
                        "mean_shot_sec": round(float(lens.mean()), 2) if len(lens) else 0}
        oracle = self.oracle()
        if oracle is not None:
            res["vs_oracle"] = timeline_metrics(labels, oracle, self.cfg.fps)
            res["vs_oracle"].pop("confusion_ref_rows_pred_cols", None)
            res["coverage"] = speaker_coverage(labels, self.truth(), self.cfg.cameras)
            if source != "truth":
                res["asd"] = asd_metrics(probs, self.truth())
        return res

    def oracle_payload(self) -> Optional[list]:
        o = self.oracle()
        if o is None:
            return None
        return self.shots_payload(o, self.probs_for("truth", 1.0), DirectorConfig())

    def benchmark(self) -> list:
        """Default settings, every evidence source and both directors, against the oracle edit."""
        if self._bench is None:
            rows = []
            all_mics = bool(self.cfg.mics) and all(p in self.cfg.mics for p in self.cfg.people)
            sources = [("mic", "Mics"), ("visual", "Faces (ASD)"), ("fused", "Faces + mics")] if all_mics else [("visual", "Faces (ASD)")]
            for source, label in sources:
                for method in ("rules", "viterbi"):
                    r = self.run_director({"method": method}, source)
                    row = {"source": source, "label": label, "method": method, **r["stats"]}
                    if "vs_oracle" in r:
                        v = r["vs_oracle"]
                        row.update({"agreement": v["agreement"], "cut_f1": v["cut_f1"],
                                    "cut_precision": v["cut_precision"], "cut_recall": v["cut_recall"]})
                    if "asd" in r:
                        row["asd_mean_ap"] = r["asd"].get("mean_ap")
                    if "coverage" in r:
                        row.update({k: r["coverage"].get(k) for k in ("speaker_visible", "speaker_closeup")})
                    rows.append(row)
            self._bench = rows
        return self._bench


class Jobs:
    """Background analysis jobs with step-level progress for the 'preparing' screen."""

    STEPS = ["Audio and sync", "Face detection and tracking", "Active speaker detection", "Fusion",
             "Director and export"]

    def __init__(self):
        self.jobs: Dict[str, dict] = {}

    def start(self, sess: SessionData, on_done: Callable[[], None]) -> dict:
        job = self.jobs.get(sess.id)
        if job and job["state"] == "running":
            return job
        job = {"session": sess.id, "state": "running", "step": 0, "steps": self.STEPS, "log": [],
               "started": time.time(), "error": None}
        self.jobs[sess.id] = job

        def log(msg: str) -> None:
            job["log"].append(msg)
            m = msg.lower()
            if m.startswith("asd model"):
                job["step"] = 1
            elif "face tracks assigned" in m:
                job["step"] = 2
            print(f"[{sess.id}] {msg}", flush=True)

        def work() -> None:
            try:
                with sess.lock:
                    result = analyse(sess.cfg, sess.out, log)
                    job["step"] = 3
                    job["step"] = 4
                    decide_and_export(sess.cfg, sess.out, result, log)
                    sess.reset_cache()
                job["state"] = "done"
                job["step"] = len(self.STEPS)
                on_done()
            except Exception as e:  # shown in the interface
                job["state"], job["error"] = "error", f"{type(e).__name__}: {e}"

        threading.Thread(target=work, daemon=True).start()
        return job


def discover(root: Path) -> Dict[str, SessionData]:
    out = {}
    for y in sorted(root.glob("*/session.yaml")):
        try:
            s = SessionData(y.parent)
            out[s.id] = s
        except Exception as e:
            print(f"skipping {y.parent}: {e}")
    return out
