"""Local demo interface (Streamlit): analyse a session, watch the director view, re-cut live.

Start with:  asd-director app path/to/session.yaml
"""
from __future__ import annotations

import argparse
import copy
import sys
from pathlib import Path

import altair as alt
import numpy as np
import pandas as pd
import streamlit as st

from asd_director.config import load_config
from asd_director.director import labels_to_shots
from asd_director.pipeline import analyse, decide_and_export, load_analysis

PREVIEW_FPS = 5  # timeline chart resolution


def _args():
    p = argparse.ArgumentParser()
    p.add_argument("--config", default="")
    p.add_argument("--out", default="")
    a, _ = p.parse_known_args(sys.argv[1:])
    return a


def _shots_frame(labels, fps, row):
    return pd.DataFrame([{"row": row, "camera": s.camera, "start": s.start / fps, "end": s.end / fps}
                         for s in labels_to_shots(labels)])


def timeline_chart(analysis, labels, fps, reference=None):
    step = max(1, fps // PREVIEW_FPS)
    probs = analysis["probs"]
    t = np.arange(0, analysis["n_frames"], step) / fps
    lines = pd.concat([pd.DataFrame({"time": t, "person": p, "probability": np.nan_to_num(v[::step])})
                       for p, v in probs.items()])
    prob_chart = alt.Chart(lines).mark_line(strokeWidth=1.5).encode(
        x=alt.X("time:Q", title="time (s)"),
        y=alt.Y("probability:Q", title="speaking probability", scale=alt.Scale(domain=[0, 1])),
        color=alt.Color("person:N", title="person", scale=alt.Scale(scheme="set1")),
    ).properties(height=180)
    bands = [_shots_frame(labels, fps, "automatic")]
    if reference is not None:
        bands.append(_shots_frame(reference, fps, "editor"))
    shot_chart = alt.Chart(pd.concat(bands)).mark_bar(height=18).encode(
        x=alt.X("start:Q", title=None), x2="end:Q",
        y=alt.Y("row:N", title=None, sort=["automatic", "editor"]),
        color=alt.Color("camera:N", title="camera", scale=alt.Scale(scheme="tableau10")),
        tooltip=["row", "camera", alt.Tooltip("start:Q", format=".2f"), alt.Tooltip("end:Q", format=".2f")],
    ).properties(height=40 * len(bands))
    return alt.vconcat(shot_chart, prob_chart).resolve_scale(color="independent")


def main():
    st.set_page_config(page_title="ASD-Director", layout="wide")
    args = _args()
    st.title("ASD-Director")
    st.caption("Active speaker detection based automatic camera selection for multi-camera recordings")

    with st.sidebar:
        cfg_path = st.text_input("Session config (.yaml)", value=args.config)
        if not cfg_path or not Path(cfg_path).exists():
            st.info("Enter the path of a session.yaml")
            st.stop()
        cfg = load_config(cfg_path)
        out = Path(args.out or Path(cfg_path).with_name("output"))
        st.write(f"Output: `{out}`")
        st.subheader("Director")
        d = copy.deepcopy(cfg.director)
        d.method = st.radio("Method", ["rules", "viterbi"], index=0 if d.method == "rules" else 1, horizontal=True)
        d.min_shot_sec = st.slider("Minimum shot length (s)", 0.5, 6.0, float(d.min_shot_sec), 0.25)
        d.min_turn_sec = st.slider("Ignore speech shorter than (s)", 0.0, 2.0, float(d.min_turn_sec), 0.1)
        d.lead_sec = st.slider("Cut before speech onset (s)", 0.0, 1.0, float(d.lead_sec), 0.04)
        d.overlap_to_wide = st.checkbox("Overlapping speech -> wide shot", value=d.overlap_to_wide)
        if d.method == "viterbi":
            d.switch_cost_sec = st.slider("Cut penalty (s of confident speech)", 0.1, 3.0, float(d.switch_cost_sec), 0.1)
        cfg.director = d
        run_clicked = st.button("Analyse session", type="primary", width="stretch")

    cache = out / "work" / "analysis.pkl"
    if run_clicked:
        with st.status("Analysing cameras ...", expanded=True) as status:
            analysis = analyse(cfg, out, log=lambda m: status.write(m))
            status.update(label="Analysis finished", state="complete")
        st.session_state["analysis"] = analysis
    if "analysis" not in st.session_state:
        if cache.exists():
            st.session_state["analysis"] = load_analysis(out)
        else:
            st.info("No cached analysis yet: press **Analyse session**.")
            st.stop()
    analysis = st.session_state["analysis"]

    res = decide_and_export(cfg, out, analysis, log=lambda m: None)
    rep = res["report"]
    cols = st.columns(5)
    cols[0].metric("Shots", rep["shots"])
    cols[1].metric("Cuts / min", rep["cuts_per_min"])
    cols[2].metric("Mean shot (s)", rep["mean_shot_sec"])
    ev = rep.get("evaluation_timeline")
    if ev:
        cols[3].metric("Agreement with editor", f"{ev['agreement'] * 100:.1f}%")
        cols[4].metric("Cut F1 (±0.5 s)", f"{ev['cut_f1']:.2f}")

    reference = None
    if cfg.reference_timeline:
        from asd_director.evaluate import load_reference_timeline
        reference = load_reference_timeline(cfg.path(cfg.reference_timeline), cfg, analysis["n_frames"])
    st.altair_chart(timeline_chart(analysis, res["labels"], cfg.fps, reference), width="stretch")

    left, right = st.columns(2)
    with left:
        st.subheader("Director view")
        secs = st.number_input("Render first N seconds (0 = all)", 0, 3600, 60, 10)
        if st.button("Render director view"):
            from asd_director.render import render_director_view
            with st.spinner("Rendering ..."):
                render_director_view(cfg, analysis["offsets"], res["labels"], analysis["camera_tracks"],
                                     analysis["probs"], out / "director_view.mp4",
                                     max_frames=int(secs * cfg.fps) if secs else None)
        if (out / "director_view.mp4").exists():
            st.video(str(out / "director_view.mp4"))
    with right:
        st.subheader("Program (automatic edit)")
        if st.button("Render program video"):
            from asd_director.render import render_program
            with st.spinner("Rendering ..."):
                render_program(res["shots"], cfg, analysis["offsets"], out / "program.mp4")
        if (out / "program.mp4").exists():
            st.video(str(out / "program.mp4"))

    st.subheader("Exports for DaVinci Resolve")
    c1, c2, c3 = st.columns(3)
    for col, name in zip((c1, c2, c3), ("timeline.edl", "timeline.otio", "shots.csv")):
        f = out / name
        if f.exists():
            col.download_button(f"Download {name}", f.read_bytes(), file_name=name, width="stretch")
    with st.expander("Report (JSON)"):
        st.json(rep)


if __name__ == "__main__":
    main()
