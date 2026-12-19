"""The desk's HTTP API on a small synthetic session (no video decoding: the analysis is written directly)."""
import pickle
import shutil
import subprocess

import numpy as np
import pytest
import yaml

fastapi = pytest.importorskip("fastapi")
from fastapi.testclient import TestClient  # noqa: E402

from asd_director.ui.server import create_app  # noqa: E402

FPS, N = 25, 25 * 60


def speech(spans):
    y = np.zeros(N)
    for a, b in spans:
        y[int(a * FPS):int(b * FPS)] = 1.0
    return y


@pytest.fixture()
def client(tmp_path):
    root = tmp_path / "sessions"
    s = root / "demo"
    (s / "video").mkdir(parents=True)
    (s / "audio").mkdir()
    (s / "out" / "work").mkdir(parents=True)
    if not shutil.which("ffmpeg"):
        pytest.skip("ffmpeg not installed")
    ff = ["ffmpeg", "-y", "-v", "error"]
    subprocess.run(ff + ["-f", "lavfi", "-i", "testsrc=size=160x120:rate=25", "-t", "2", "-pix_fmt", "yuv420p",
                         str(s / "video" / "a.mp4")], check=True)
    for f in ("b.mp4", "w.mp4"):
        shutil.copy(s / "video" / "a.mp4", s / "video" / f)
    subprocess.run(ff + ["-f", "lavfi", "-i", "sine=frequency=440:sample_rate=16000", "-t", "2", str(s / "audio" / "master.wav")],
                   check=True)
    cfg = {
        "name": "Demo", "fps": FPS, "people": ["A", "B"],
        "audio": {"master": "audio/master.wav"},
        "cameras": [
            {"id": "CA", "file": "video/a.mp4", "shot": "closeup", "offset": 0, "people": ["A"]},
            {"id": "CB", "file": "video/b.mp4", "shot": "closeup", "offset": 0, "people": ["B"]},
            {"id": "W", "file": "video/w.mp4", "shot": "wide", "offset": 0, "people": ["A", "B"], "asd": False},
        ],
        "evaluation": {"reference_speech": "speech.csv"},
    }
    (s / "session.yaml").write_text(yaml.safe_dump(cfg))
    (s / "speech.csv").write_text("person,start,end\nA,0,20\nB,25,50\n")
    truth = {"A": speech([(0, 20)]), "B": speech([(25, 50)])}
    rng = np.random.default_rng(0)
    visual = {p: np.clip(0.8 * y + 0.1 + 0.05 * rng.standard_normal(N), 0, 1) for p, y in truth.items()}
    track = lambda p: {"frames": np.arange(N), "boxes": np.tile([10.0, 10.0, 60.0, 60.0], (N, 1)),  # noqa: E731
                       "scores": np.full(N, 0.9), "person": p}
    analysis = {
        "n_frames": N, "offsets": {"CA": 0.0, "CB": 0.0, "W": 0.0}, "sync_confidence": {}, "durations": {},
        "camera_tracks": {"CA": [track("A")], "CB": [track("B")], "W": []},
        "visual": visual, "mics": {}, "probs": visual,
        "avail": {c: np.ones(N, bool) for c in ("CA", "CB", "W")}, "asd_model": "lr_asd:talkset:1-2-4",
    }
    (s / "out" / "work" / "analysis.pkl").write_bytes(pickle.dumps(analysis))
    return TestClient(create_app(str(root)))


def test_session_list_and_meta(client):
    lst = client.get("/api/sessions").json()
    assert [x["id"] for x in lst] == ["demo"] and lst[0]["analysed"]
    meta = client.get("/api/sessions/demo").json()
    assert [c["id"] for c in meta["cameras"]] == ["CA", "CB", "W"]
    assert meta["all_mics"] is False


def test_direct_follows_the_speakers(client):
    r = client.post("/api/sessions/demo/direct", json={"params": {"method": "rules"}, "source": "visual"}).json()
    cams = [s["camera"] for s in r["shots"]]
    assert cams[0] == "CA" and "CB" in cams
    assert r["vs_oracle"]["agreement"] > 0.9
    r2 = client.post("/api/sessions/demo/direct", json={"params": {"method": "viterbi"}, "source": "visual"}).json()
    assert r2["stats"]["shots"] >= 2


def test_series_faces_and_benchmark(client):
    assert set(client.get("/api/sessions/demo/series").json()["fused"]) == {"A", "B"}
    faces = client.get("/api/sessions/demo/faces/CA").json()
    assert faces["tracks"][0]["person"] == "A" and faces["tracks"][0]["len"] == N
    rows = client.get("/api/sessions/demo/benchmark").json()["rows"]
    assert {r["source"] for r in rows} == {"visual"}       # no mics -> face evidence only


def test_media_range_and_path_safety(client):
    r = client.get("/media/demo/video/a.mp4", headers={"Range": "bytes=0-99"})
    assert r.status_code == 206 and len(r.content) == 100
    assert client.get("/media/demo/../session.yaml").status_code in (400, 403, 404)
    assert client.get("/media/demo/%2e%2e/%2e%2e/etc/passwd").status_code in (400, 403, 404)


def test_export_edl(client):
    shots = client.post("/api/sessions/demo/direct", json={"source": "visual"}).json()["shots"]
    r = client.post("/api/sessions/demo/export/edl", json={"shots": shots})
    assert r.status_code == 200 and "TITLE" in r.text
    assert client.post("/api/sessions/demo/export/edl", json={"shots": []}).status_code == 400
