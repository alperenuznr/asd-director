"""The OTIO timeline is written as plain JSON; when opentimelineio is installed, it must read it back."""
import json

import pytest
import yaml

from asd_director.config import load_config
from asd_director.director.base import Shot
from asd_director.export import RECORD_START, write_edl, write_otio


@pytest.fixture()
def cfg(tmp_path):
    (tmp_path / "session.yaml").write_text(yaml.safe_dump({
        "name": "Demo", "fps": 25, "people": ["A", "B"], "audio": {"master": "master.wav"},
        "cameras": [{"id": "CA", "file": "a.mp4", "shot": "closeup", "people": ["A"]},
                    {"id": "W", "file": "w.mp4", "shot": "wide", "people": ["A", "B"]}],
    }))
    return load_config(tmp_path / "session.yaml")


SHOTS = [Shot("CA", 0, 100), Shot("W", 100, 160), Shot("CA", 160, 250)]


def test_otio_json_structure(cfg, tmp_path):
    p = write_otio(SHOTS, cfg, {"CA": 0.0, "W": 0.4}, {"CA": 10.0, "W": 10.0}, 250, tmp_path / "t.otio")
    d = json.loads(open(p).read())
    assert d["OTIO_SCHEMA"] == "Timeline.1" and d["global_start_time"]["value"] == RECORD_START * 25
    video, audio = d["tracks"]["children"]
    assert video["kind"] == "Video" and [c["name"] for c in video["children"]] == ["CA", "W", "CA"]
    assert [c["source_range"]["duration"]["value"] for c in video["children"]] == [100, 60, 90]
    assert audio["children"][0]["source_range"]["duration"]["value"] == 250


def test_otio_reads_back_with_the_library(cfg, tmp_path):
    otio = pytest.importorskip("opentimelineio")
    p = write_otio(SHOTS, cfg, {"CA": 0.0, "W": 0.4}, {"CA": 10.0, "W": 10.0}, 250, tmp_path / "t.otio")
    tl = otio.adapters.read_from_file(p)
    clips = list(tl.video_tracks()[0].find_clips())
    assert [c.name for c in clips] == ["CA", "W", "CA"]
    assert clips[1].source_range.start_time.value == 100 - 0.4 * 25   # camera W started 0.4 s late
    assert tl.duration().value == 250


def test_edl_has_one_event_per_shot(cfg, tmp_path):
    text = open(write_edl(SHOTS, cfg, {"CA": 0.0, "W": 0.0}, tmp_path / "t.edl")).read()
    assert text.startswith("TITLE") and text.count("* FROM CLIP NAME") == 3
