"""Command line interface: ``asd-director run|direct|eval|sync|synth``."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np


def _cmd_run(a):
    from .config import load_config
    from .pipeline import analyse, decide_and_export
    cfg = load_config(a.config)
    out = Path(a.out or Path(a.config).with_name("output"))
    if a.force:
        for p in (out / "work").glob("*.pkl"):
            p.unlink()
    analysis = analyse(cfg, out, detect_every=a.detect_every)
    res = decide_and_export(cfg, out, analysis)
    _render(a, cfg, out, analysis, res)


def _cmd_direct(a):
    """Re-run only the director + exports on cached analysis (fast iteration on editing rules)."""
    from .config import load_config
    from .pipeline import decide_and_export, load_analysis
    cfg = load_config(a.config)
    out = Path(a.out or Path(a.config).with_name("output"))
    if a.method:
        cfg.director.method = a.method
    analysis = load_analysis(out)
    res = decide_and_export(cfg, out, analysis)
    _render(a, cfg, out, analysis, res)


def _render(a, cfg, out, analysis, res):
    from .render import render_director_view, render_program
    targets = {t.strip() for t in (a.render or "").split(",") if t.strip()}
    if "program" in targets:
        p = render_program(res["shots"], cfg, analysis["offsets"], out / "program.mp4")
        print(f"[asd-director] program video -> {p}")
    if "view" in targets:
        max_frames = int(a.view_seconds * cfg.fps) if a.view_seconds else None
        p = render_director_view(cfg, analysis["offsets"], res["labels"], analysis["camera_tracks"],
                                 analysis["probs"], out / "director_view.mp4", max_frames=max_frames)
        print(f"[asd-director] director view -> {p}")


def _cmd_eval(a):
    from .config import load_config
    from .evaluate import asd_metrics, load_reference_timeline, load_speech_labels, timeline_metrics
    from .pipeline import load_analysis
    cfg = load_config(a.config)
    out = Path(a.out or Path(a.config).with_name("output"))
    analysis = load_analysis(out)
    labels = np.load(out / "work" / "labels.npy", allow_pickle=True).astype(object)
    res = {}
    if a.ref:
        ref = load_reference_timeline(a.ref, cfg, analysis["n_frames"])
        res["timeline"] = timeline_metrics(labels, ref, cfg.fps, a.tolerance)
    if a.speech:
        truth = load_speech_labels(a.speech, cfg.people, cfg.fps, analysis["n_frames"])
        res["asd"] = asd_metrics(analysis["probs"], truth)
    print(json.dumps(res, indent=2, ensure_ascii=False))


def _cmd_sync(a):
    from .media import extract_audio, read_wav
    from .sync import estimate_offset
    import tempfile
    with tempfile.TemporaryDirectory() as td:
        ra = read_wav(extract_audio(a.reference, Path(td) / "a.wav"))[1]
        rb = read_wav(extract_audio(a.other, Path(td) / "b.wav"))[1]
    off, conf = estimate_offset(ra, rb, 16000)
    print(f"offset {off:+.3f} s (master_time = other_time + offset), peak/rms {conf:.1f}")


def _cmd_synth(a):
    from .synth import make_synthetic_session
    p = make_synthetic_session(a.video, a.out)
    print(f"[asd-director] synthetic session config -> {p}")


def _cmd_app(a):
    import subprocess
    app = Path(__file__).with_name("app.py")
    cmd = [sys.executable, "-m", "streamlit", "run", str(app), "--server.headless", "false", "--"]
    if a.config:
        cmd += ["--config", str(Path(a.config).resolve())]
    if a.out:
        cmd += ["--out", str(Path(a.out).resolve())]
    raise SystemExit(subprocess.call(cmd))


def main(argv=None):
    ap = argparse.ArgumentParser(prog="asd-director",
                                 description="Active speaker detection based automatic multi-camera editing")
    sub = ap.add_subparsers(dest="cmd", required=True)

    r = sub.add_parser("run", help="analyse a session and export the edit")
    r.add_argument("config")
    r.add_argument("--out")
    r.add_argument("--render", default="", help="comma list: program,view")
    r.add_argument("--view-seconds", type=float, default=None, help="limit the director view length")
    r.add_argument("--detect-every", type=int, default=1, help="run face detection every N frames")
    r.add_argument("--force", action="store_true", help="ignore cached analysis")
    r.set_defaults(func=_cmd_run)

    d = sub.add_parser("direct", help="re-run camera selection on cached analysis")
    d.add_argument("config")
    d.add_argument("--out")
    d.add_argument("--method", choices=["rules", "viterbi"])
    d.add_argument("--render", default="")
    d.add_argument("--view-seconds", type=float, default=None)
    d.set_defaults(func=_cmd_direct)

    e = sub.add_parser("eval", help="compare with an editor timeline / speech labels")
    e.add_argument("config")
    e.add_argument("--out")
    e.add_argument("--ref", help="editor timeline: .edl, .csv (start,end,camera) or .otio")
    e.add_argument("--speech", help="speech labels csv: person,start,end")
    e.add_argument("--tolerance", type=float, default=0.5, help="cut matching tolerance in seconds")
    e.set_defaults(func=_cmd_eval)

    s = sub.add_parser("sync", help="estimate the offset between two recordings")
    s.add_argument("reference")
    s.add_argument("other")
    s.set_defaults(func=_cmd_sync)

    y = sub.add_parser("synth", help="make a synthetic 3-camera session from one wide two-person video")
    y.add_argument("video")
    y.add_argument("--out", required=True)
    y.set_defaults(func=_cmd_synth)

    g = sub.add_parser("app", help="open the local demo interface in the browser")
    g.add_argument("config", nargs="?")
    g.add_argument("--out")
    g.set_defaults(func=_cmd_app)

    args = ap.parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    sys.exit(main())
