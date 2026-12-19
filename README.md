# ASD-Director

Automatic camera selection for multi-camera videocasts, interviews and meetings, driven by **audio-visual
active speaker detection (ASD)**. Given the camera files of a session, it finds who is speaking
at every frame and produces an edit that DaVinci Resolve (or any NLE) can import.

> Course project for *Introduction to Deep Learning* (ESOGÜ, Fall 2026–27).
> Group: Alperan Uzuner, Emir Kayır (see `GROUP.txt`).

![The ASD-Director desk on AMI meeting IS1009b](docs/img/desk.jpg)
*The desk: program view with the on-air tally, every camera with face boxes and speaking probability,
the automatic cut against the reference cut, and the director settings (AMI Meeting Corpus, CC BY 4.0).*

```
cameras + audio ─► 1 sync (GCC-PHAT) ─► 2 face detection (YuNet) + tracking (IoU)
                ─► 3 ASD per face track (LR-ASD / Light-ASD) ─► 4 track → person mapping
                ─► (+ mic activity fusion) ─► 5 director (rules | Viterbi) ─► EDL / OTIO / MP4
```

## Install

Requires Python 3.10+ and `ffmpeg` on the PATH (`brew install ffmpeg` on macOS).

```bash
git clone https://github.com/alperenuznr/asd-director && cd asd-director
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev,ui]"
pytest -q            # unit tests, ~5 s
```

Model weights (Light-ASD, LR-ASD, YuNet; all MIT) are included in `weights/`, so the tool runs
offline. On Apple Silicon the ASD model uses the GPU through PyTorch MPS automatically.

## The desk (interface)

```bash
asd-director ui --sessions sessions/       # opens http://127.0.0.1:8765
```

A local editing desk in the browser. Every session folder (`sessions/<name>/session.yaml`) is a card;
an unanalysed session shows the analysis steps live. In a session:

- **Program + cameras**: the automatic cut plays with the master audio; every camera shows its face
  boxes with the speaking probability (colour = person, solid = speaking); the red tally marks the camera on air.
  `M` switches to the multiview grid.
- **Timeline**: automatic cut, reference cut, and one lane per person with the speaking probability
  and the true speech. Wheel to zoom, click to seek.
- **Director**: evidence (faces, mics, both), rules or Viterbi, and every setting as a slider;
  the cut is recomputed in about 0.1 s and compared with the reference cut.
- **Metrics**: ASD average precision per person and a comparison of all directors.
- **Export**: EDL, OpenTimelineIO and shot list for DaVinci Resolve / Premiere.

Keys: `space` play/pause · `←/→` 1 s · `shift+←/→` 1 frame · `M` multiview · `1-4` panels.

## Results

Three AMI meetings (IS1009b, IS1008c, ES2004c; 33 min, four close-ups, a room view and a headset per
person), no training on AMI. Full tables in [`docs/results.md`](docs/results.md), the report in
[`docs/report/ASD-Director_report.pdf`](docs/report/ASD-Director_report.pdf) and the slides in
[`docs/presentation/`](docs/presentation/).

| | Faces (LR-ASD) | Headsets | Faces + headsets |
|---|---:|---:|---:|
| Speaker detection, mean AP | 79.1 % | 80.6 % | **87.5 %** |
| Cut agreement with the reference (rules) | 80.8 % | 85.3 % | **90.3 %** |
| Cuts per minute (reference 2.5) | 3.8 | 3.4 | 2.9 |

Following the loudest microphone in every frame, without editing rules, gives 61 cuts per minute.

## Data: AMI Meeting Corpus

The evaluation uses the AMI Meeting Corpus (CC BY 4.0): four-person meetings recorded with one
close-up camera per person, room-view cameras and one headset microphone per person, all on a common
timeline, with manual word timings (who speaks when).

```bash
# signals from https://groups.inf.ed.ac.uk/ami/download/ (close-ups, room views, individual headsets)
# and the manual annotations ami_public_manual_1.6.2.zip
python tools/ami_prepare.py --meeting IS1009b --signals amicorpus/ --annotations ami_manual/ \
    --duration 780 --out sessions/IS1009b --room-views '{"C": ["D","B","A","C"]}'
python tools/ami_prepare.py --meeting IS1008c --signals amicorpus/ --annotations ami_manual/ \
    --duration 580 --out sessions/IS1008c --room-views '{"C": ["D","B","A","C"]}'
python tools/ami_prepare.py --meeting ES2004c --signals amicorpus/ --annotations ami_manual/ \
    --duration 600 --out sessions/ES2004c --room-views '{"Corner": ["A","B","C","D"]}'
for m in IS1009b IS1008c ES2004c; do asd-director run sessions/$m/session.yaml --out sessions/$m/out; done
python tools/ami_experiments.py sessions/       # both ASD networks, directors vs the reference cut, sweeps
python docs/report/make_report.py               # the PDF report and docs/results.md from results/ami_results.json
```

## Command line

```bash
# analyse + export the edit, and render the program and the debug "director view"
asd-director run path/to/session.yaml --out path/to/output --render program,view

# change editing rules and re-cut in seconds (re-uses the cached analysis)
asd-director direct path/to/session.yaml --out path/to/output --method viterbi

# compare with an editor's cut (EDL exported from Resolve) and/or speech labels
asd-director eval path/to/session.yaml --out path/to/output --ref editor_cut.edl --speech speech.csv
```

A session file lists the cameras (file, shot type, people from left to right), optional per-person
microphones and the director settings; see `configs/example_session.yaml`.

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

## Speed (CPU, 2 cores, no GPU)

Face tracking takes about 5 ms per frame at 288p, LR-ASD about 13 ms per face-frame and Light-ASD about
25 ms (`python tools/bench_asd.py`). A 13-minute AMI meeting with four close-ups is analysed in about
20 minutes; after that every director setting re-cuts the whole meeting in about 0.1 s. Apple Silicon
(MPS) and CUDA GPUs are used automatically and are much faster. `--detect-every 2` or a lower
`analysis.height` trade accuracy for speed.

## Credits and licences

- Light-ASD: Liao et al., *A Light Weight Model for Active Speaker Detection*, CVPR 2023 — MIT
- LR-ASD: Liao et al., *LR-ASD: Lightweight and Robust Network for Active Speaker Detection*, IJCV 2025 — MIT
- YuNet face detector: OpenCV Zoo — MIT
- Pipeline design follows the TalkNet / Light-ASD demos (Tao et al., ACM MM 2021)
- AMI Meeting Corpus: Carletta et al., MLMI 2005 — CC BY 4.0
- Interface fonts: Big Shoulders Display, Instrument Sans, JetBrains Mono — SIL OFL 1.1 (`asd_director/ui/static/fonts/`)

See `third_party_licenses/`. This repository: MIT.
