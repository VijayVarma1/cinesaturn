"""Phase 11 rework (owner review of project #22: ~36 of 56 s frozen): shot timing follows the clip, stills move,
and the render QA fails an animated film that stands still without a reason."""

import subprocess
from types import SimpleNamespace as NS

import pytest

from app.editing import ffmpeg
from app.editing.final import production_qa
from app.editing.timeline import build_content

TOOL = ffmpeg.discover()
pytestmark = pytest.mark.skipif(not TOOL["available"], reason="FFmpeg not installed")


def spec(sid, kind="medium", movement="static", seconds=6.0, version="1.4"):
    return {"shot_id": sid, "scene": 1, "assembly": version, "disclosure_label": None,
            "shot": {"shot_type": kind, "movement": movement, "duration_seconds": seconds, "transition": "cut",
                     "description": ""}}


def test_timing_follows_clips_and_stills_get_camera_motion():
    specs = [spec("S1", seconds=8.0), spec("S2"), spec("S3", kind="text_card"), spec("S4", seconds=3.0)]
    stills = {s["shot_id"]: NS(id=i, sha256="x", width=1344, height=768) for i, s in enumerate(specs, 1)}
    videos = {"S1": NS(id=9, sha256="v", spec={"mode": "movement", "seconds": 5.042})}
    clips = build_content(specs, stills, videos=videos)["clips"]
    assert clips[0]["duration"] == round(5.042 * 1.25, 2)          # no longer than the clip can fill: no hold
    assert clips[1]["motion"] == "zoom_in" and clips[1]["motion_strength"] == 0.06   # a still moves gently
    assert clips[2]["hold"] and clips[2]["motion"] == "static"      # a text card is an intentional hold
    old = build_content([spec("S1", version="1.3")], stills, videos=videos)["clips"][0]
    assert old["duration"] == 6.0 and old["motion"] == "static"     # finished projects keep their timing


def film(path, moving, frozen):
    """`moving` seconds of changing picture, then `frozen` seconds of one held frame."""
    subprocess.run([TOOL["path"], "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi", "-i",
                    f"testsrc2=size=320x180:rate=24:duration={moving}", "-f", "lavfi", "-i",
                    f"sine=frequency=330:duration={moving + frozen}", "-vf",
                    f"tpad=stop_mode=clone:stop_duration={frozen}", "-c:v", "libx264", "-pix_fmt", "yuv420p",
                    "-c:a", "aac", "-shortest", str(path)], check=True, stdin=subprocess.DEVNULL)


def qa(path, hold):
    timing = [{"shot_id": "S1", "start": 0.0, "end": 3.0, "motion": "video", "hold": False, "video_played": 3.0,
               "label": None},
              {"shot_id": "S2", "start": 3.0, "end": 6.0, "motion": "static", "hold": hold, "video_played": None,
               "label": None}]
    s = {"width": 320, "height": 180, "fps": 24}
    return production_qa(TOOL, path, s, 6.0, timing, {"clips": [], "fade_in": False, "fade_out": False}, [], False)


def test_unexplained_frozen_stretch_fails_an_animated_film(tmp_path):
    path = tmp_path / "f.mp4"
    film(path, 3.0, 3.0)
    report = qa(path, hold=False)
    assert not report["passed"] and any(c.startswith("frozen 2.9") and c.endswith("6.00s") for c in report["critical"])
    a = report["animation"]
    assert a["animated_seconds"] == 3.0 and a["unexplained_frozen_seconds"] > 2.5 and a["frozen"]
    held = qa(path, hold=True)                                     # the same picture held on purpose is fine
    assert not any("frozen" in c for c in held["critical"]) and held["animation"]["intentional_hold_seconds"] == 3.0
