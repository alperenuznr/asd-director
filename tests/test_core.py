"""Unit tests that run without video files or model weights."""
import numpy as np
import pytest

from asd_director.config import CameraConfig, DirectorConfig, PersonSlot
from asd_director.director import direct, labels_to_shots
from asd_director.director.base import enforce_min_shot, hysteresis
from asd_director.evaluate import average_precision, cut_points, match_cuts, timeline_metrics
from asd_director.faces.tracker import iou_matrix, track_faces
from asd_director.sync import estimate_offset

FPS = 25


def cams():
    return [
        CameraConfig("WIDE", "wide.mp4", [PersonSlot("A"), PersonSlot("B")], shot="wide"),
        CameraConfig("CAM_A", "a.mp4", [PersonSlot("A")]),
        CameraConfig("CAM_B", "b.mp4", [PersonSlot("B")]),
    ]


def speech(n, segments):
    x = np.full(n, 0.05)
    for s, e in segments:
        x[int(s * FPS):int(e * FPS)] = 0.95
    return x


# ------------------------------------------------------------------ sync
def test_sync_recovers_known_offset():
    rng = np.random.default_rng(0)
    sr = 16000
    master = (rng.standard_normal(sr * 20) * 3000).astype(np.int16)
    late = 1.37  # the other recorder started 1.37 s after the master
    other = master[int(late * sr):]
    off, conf = estimate_offset(master, other, sr)
    assert abs(off - late) < 0.002
    assert conf > 10


# ------------------------------------------------------------------ tracking
def test_tracker_links_two_faces_and_fills_gaps():
    dets = []
    for f in range(60):
        frame = [[10 + f, 10, 60 + f, 60, 0.9], [200, 20, 250, 70, 0.9]]
        if f in (20, 21, 22):  # missed detections of face 1
            frame = frame[1:]
        dets.append(np.array(frame, np.float32))
    tracks = track_faces(dets, min_length=10)
    assert len(tracks) == 2
    assert all(len(t) == 60 for t in tracks)


def test_iou_matrix_identity():
    b = np.array([[0, 0, 10, 10], [20, 20, 30, 30]], float)
    m = iou_matrix(b, b)
    assert np.allclose(np.diag(m), 1)
    assert m[0, 1] == 0


# ------------------------------------------------------------------ director
def test_hysteresis_and_min_shot():
    x = np.array([0.1, 0.7, 0.5, 0.45, 0.3, 0.65])
    assert hysteresis(x, 0.6, 0.4).tolist() == [False, True, True, True, False, True]
    lab = np.array(["A"] * 10 + ["B"] * 3 + ["A"] * 10, dtype=object)
    assert enforce_min_shot(lab, 5).tolist() == ["A"] * 23


def test_rules_director_basic_turns():
    n = 20 * FPS
    probs = {"A": speech(n, [(0, 6), (12, 20)]), "B": speech(n, [(6, 12), (8.0, 8.3)])}
    avail = {c.id: np.ones(n, bool) for c in cams()}
    labels = direct(probs, cams(), avail, FPS, DirectorConfig(method="rules", min_shot_sec=2.0))
    shots = labels_to_shots(labels)
    assert [s.camera for s in shots] == ["CAM_A", "CAM_B", "CAM_A"]
    assert abs(shots[1].start - 6 * FPS) <= 2


def test_rules_director_backchannel_does_not_cut():
    n = 12 * FPS
    probs = {"A": speech(n, [(0, 12)]), "B": speech(n, [(5, 5.4)])}  # B says "hı hı"
    avail = {c.id: np.ones(n, bool) for c in cams()}
    labels = direct(probs, cams(), avail, FPS, DirectorConfig(min_turn_sec=0.8))
    assert set(labels.tolist()) == {"CAM_A"}


def test_rules_director_overlap_goes_wide():
    n = 12 * FPS
    probs = {"A": speech(n, [(0, 12)]), "B": speech(n, [(4, 9)])}
    avail = {c.id: np.ones(n, bool) for c in cams()}
    labels = direct(probs, cams(), avail, FPS, DirectorConfig())
    assert [s.camera for s in labels_to_shots(labels)] == ["CAM_A", "WIDE", "CAM_A"]


def test_viterbi_director_and_availability():
    n = 20 * FPS
    probs = {"A": speech(n, [(0, 10)]), "B": speech(n, [(10, 20)])}
    avail = {c.id: np.ones(n, bool) for c in cams()}
    avail["CAM_B"][: 15 * FPS] = False  # camera B started late
    labels = direct(probs, cams(), avail, FPS, DirectorConfig(method="viterbi"))
    assert labels[5 * FPS] == "CAM_A"
    assert labels[12 * FPS] == "WIDE"     # B speaks but CAM_B is not recording yet
    assert labels[18 * FPS] == "CAM_B"


# ------------------------------------------------------------------ evaluation
def test_timeline_metrics_perfect_and_shifted():
    ref = np.array(["A"] * 50 + ["B"] * 50 + ["A"] * 50, dtype=object)
    m = timeline_metrics(ref.copy(), ref, FPS)
    assert m["agreement"] == 1.0 and m["cut_f1"] == 1.0
    shifted = np.array(["A"] * 55 + ["B"] * 50 + ["A"] * 45, dtype=object)
    m2 = timeline_metrics(shifted, ref, FPS, tolerance_sec=0.5)
    assert m2["cut_f1"] == 1.0 and m2["agreement"] < 1.0
    assert cut_points(ref).tolist() == [50, 100]
    assert match_cuts(np.array([10]), np.array([40]), 12) == 0


def test_average_precision():
    s = np.array([0.9, 0.8, 0.3, 0.1])
    y = np.array([1, 1, 0, 0], bool)
    assert average_precision(s, y) == pytest.approx(1.0)
    y2 = np.array([0, 1, 1, 0], bool)
    assert average_precision(s, y2) == pytest.approx((1 / 2 + 2 / 3) / 2)
