# ASD-Director

Automatic camera selection for multi-camera videocasts and interviews, driven by **audio-visual
active speaker detection (ASD)**. Given the camera files of a session, it finds who is speaking
at every frame and produces an edit that DaVinci Resolve (or any NLE) can import.

> Course project for *Introduction to Deep Learning* (ESOGÜ, Fall 2026–27), planned to continue
> as a graduation thesis. Research notes and roadmap live in the project document.

```
cameras + audio ─► 1 sync (GCC-PHAT) ─► 2 face detection (YuNet) + tracking (IoU)
                ─► 3 ASD per face track (LR-ASD / Light-ASD) ─► 4 track → person mapping
                ─► (+ mic activity fusion) ─► 5 director (rules | Viterbi) ─► EDL / OTIO / MP4
```

## Install

Requires Python 3.10+ and `ffmpeg` on the PATH (`brew install ffmpeg` on macOS).

```bash
git clone <this repo> && cd asd-director
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev,app]"
pytest -q            # 14 tests, ~5 s
```

Model weights (Light-ASD, LR-ASD, YuNet; all MIT) are included in `weights/`, so the tool runs
offline. On Apple Silicon the ASD model uses the GPU through PyTorch MPS automatically.

## Quick start

```bash
# 1. describe the session (cameras, people, director rules) — see configs/example_session.yaml
# 2. analyse + export the edit, and render the program and the debug "director view"
asd-director run path/to/session.yaml --out path/to/output --render program,view

# 3. change editing rules and re-cut in seconds (re-uses the cached analysis)
asd-director direct path/to/session.yaml --out path/to/output --method viterbi

# 4. compare with the editor's own cut (EDL exported from Resolve) and/or speech labels
asd-director eval path/to/session.yaml --out path/to/output --ref editor_cut.edl --speech speech.csv
```

### Demo interface

```bash
asd-director app path/to/session.yaml      # opens in the browser
```

Analyse a session, watch the director view and the automatic edit, and move the director
sliders (minimum shot length, backchannel filter, rules vs. Viterbi) to re-cut instantly.
The timeline compares the automatic cut with the editor's cut when a reference EDL is given.

No studio footage at hand? `asd-director synth wide_two_people.mp4 --out demo/` builds a
3-camera session (left half, right half, wide; with different start times) from one video.

### Outputs

| File | What it is |
| --- | --- |
| `timeline.edl` | CMX3600 EDL, one event per shot (File > Import > Timeline in Resolve) |
| `timeline.otio` | OpenTimelineIO timeline with the master audio track (Resolve 18 and later: File > Import Timeline) |
| `shots.csv` | Shot list: camera, start/end frame, record and source timecodes |
| `speaker_probs.csv` | Per-frame speaking probability per person (final and face-only) |
| `report.json` | Offsets, tracks, shot statistics and evaluation metrics |
| `program.mp4` | The automatically edited video with the master audio |
| `director_view.mp4` | All cameras with face boxes (green = speaking), the program feed and probability bars |

## How it works

| Step | Module | Notes |
| --- | --- | --- |
| Sync | `sync.py` | GCC-PHAT cross-correlation of each camera's audio against the master audio |
| Faces | `faces/` | YuNet detector (OpenCV), Hungarian IoU tracker, gap interpolation, median-smoothed crops in the ASD training geometry (112×112 grey) |
| ASD | `asd.py`, `models/` | LR-ASD (IJCV 2025) or Light-ASD (CVPR 2023); 25 fps faces + 100 Hz MFCC; multi-window averaging |
| People | `mapping.py` | Each camera lists the people it frames (left to right); background faces are ignored |
| Mics | `audio_activity.py` | Optional per-person mic level with crosstalk suppression, fused with the face score |
| Director | `director/` | `rules`: hysteresis, backchannel filter, overlap → wide, min shot length; `viterbi`: best camera path under a cut penalty |
| Export | `export.py` | EDL, OTIO, CSV, JSON |
| Evaluation | `evaluate.py` | Frame agreement with the editor, cut precision/recall/F1 (±0.5 s), cuts/min, shot lengths, ASD AP/F1 |

## Speed (CPU, 2 cores, fast mode)

About real time per camera: 20 s of 1280×720 video per camera is analysed in ~20 s
(face detection ~18 ms/frame at 540p, ASD ~9 ms per face-frame). Use `--detect-every 2` or
`analysis.height: 360` to go faster; Apple Silicon (MPS) and CUDA GPUs are much faster.

## Credits and licences

- Light-ASD: Liao et al., *A Light Weight Model for Active Speaker Detection*, CVPR 2023 — MIT
- LR-ASD: Liao et al., *LR-ASD: Lightweight and Robust Network for Active Speaker Detection*, IJCV 2025 — MIT
- YuNet face detector: OpenCV Zoo — MIT
- Pipeline design follows the TalkNet / Light-ASD demos (Tao et al., ACM MM 2021)

See `third_party_licenses/`. This repository: MIT.
