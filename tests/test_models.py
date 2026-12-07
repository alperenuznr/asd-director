"""Smoke tests for the vendored ASD models, face crop and track-to-person mapping."""
import numpy as np
import pytest

from asd_director.asd import FAST_DURATIONS, WEIGHTS_DIR, ASDScorer
from asd_director.config import CameraConfig, PersonSlot
from asd_director.faces.crop import crop_face
from asd_director.faces.tracker import Track
from asd_director.mapping import assign_tracks


@pytest.mark.parametrize("model", ["light_asd", "lr_asd"])
def test_scorer_outputs_probabilities(model):
    if not (WEIGHTS_DIR / f"{model}_talkset.model").exists():
        pytest.skip("weights not present")
    s = ASDScorer(model, "talkset", device="cpu", durations=FAST_DURATIONS)
    rng = np.random.default_rng(0)
    T = 63  # 2.52 s: exercises full windows and the tail window
    faces = rng.integers(0, 255, (T, 112, 112), dtype=np.uint8)
    audio = (rng.standard_normal(int(T / 25 * 16000)) * 1000).astype(np.int16)
    p = s.score_track(faces, audio)
    assert p.shape == (T,)
    assert np.all((p >= 0) & (p <= 1))


def test_crop_shape_and_padding():
    frame = np.full((360, 640, 3), 200, np.uint8)
    out = crop_face(frame, np.array([600, 300, 660, 380]))  # partly outside the frame
    assert out.shape == (112, 112) and out.dtype == np.uint8


def test_assign_tracks_ignores_background_faces():
    def trk(x1, size, start=0, n=50):
        return Track(frames=np.arange(start, start + n),
                     boxes=np.tile([x1, 50, x1 + size, 50 + size], (n, 1)).astype(float))
    main_l, back_l, main_r = trk(100, 120), trk(300, 70), trk(900, 110)
    cam = CameraConfig("WIDE", "w.mp4", [PersonSlot("A"), PersonSlot("B")], shot="wide")
    assigned = assign_tracks([main_l, back_l, main_r], cam, frame_width=1280)
    assert main_l.person == "A" and main_r.person == "B"
    assert back_l.person is None and len(assigned) == 2
