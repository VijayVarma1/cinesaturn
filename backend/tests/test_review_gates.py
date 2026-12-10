"""Phase 11 rework: nothing generated is approved automatically; continuity problems are caught and must be seen."""

import subprocess
from types import SimpleNamespace as NS

import pytest

from app.editing import ffmpeg
from tests.test_editing import project_with_images
from tests.test_images_gpu import engines  # noqa: F401  (fixture)
from tests.test_video import video_comfy  # noqa: F401  (fixture)

TOOL = ffmpeg.discover()
pytestmark = pytest.mark.skipif(not TOOL["available"], reason="FFmpeg not installed")


def one_clip(client, pid):
    state = client.get(f"/api/projects/{pid}/video").json()
    shot = next(s for s in state["shots"] if not s["speaks"] and s["shot_type"] != "text_card")
    client.post(f"/api/projects/{pid}/video/generate", json={"mode": "selected", "shot_ids": [shot["shot_id"]]})
    return next(s for s in client.get(f"/api/projects/{pid}/video").json()["shots"]
                if s["shot_id"] == shot["shot_id"])["clips"][-1]


def test_a_clean_clip_waits_for_a_person(client, make_project, video_comfy):  # noqa: F811
    pid, _ = project_with_images(client, make_project, "Clean clip")
    clip = one_clip(client, pid)
    assert clip["status"] == "candidate" and clip["qa"]["status"] == "checked" and not clip["qa"]["flags"]
    assert len(clip["qa"]["frames"]) == 3                                 # start, middle, end were looked at
    assert client.post(f"/api/assets/{clip['id']}/approve").json()["status"] == "approved"


def test_a_stranger_walking_in_rejects_the_clip(client, make_project, video_comfy):  # noqa: F811
    video_comfy.vision.stranger = True
    pid, _ = project_with_images(client, make_project, "Stranger")
    clip = one_clip(client, pid)
    assert clip["status"] == "rejected" and "unplanned person appears" in clip["review_note"]
    client.post(f"/api/assets/{clip['id']}/reset")
    r = client.post(f"/api/assets/{clip['id']}/approve")
    assert r.status_code == 428 and "unplanned person" in r.json()["detail"]   # a person must have watched it
    r = client.post(f"/api/assets/{clip['id']}/approve", json={"acknowledge_flags": True, "note": "Watched: fine"})
    assert r.status_code == 200 and r.json()["status"] == "approved"


def test_an_unchecked_clip_needs_confirmation(client, make_project, video_comfy, monkeypatch):  # noqa: F811
    from app.video import review
    monkeypatch.setattr(review, "_vision", lambda *a, **k: None)         # the vision model did not answer
    pid, _ = project_with_images(client, make_project, "Unchecked")
    clip = one_clip(client, pid)
    assert clip["qa"]["status"] == "unavailable" and clip["status"] == "candidate"
    assert client.post(f"/api/assets/{clip['id']}/approve").status_code == 428


@pytest.mark.parametrize("hz,heard", [(110, "male"), (210, "female")])
def test_voice_pitch_is_measured_from_the_audio(tmp_path, hz, heard):
    from app.video.review import pitch_hz, voice_range
    path = tmp_path / "v.wav"
    subprocess.run([TOOL["path"], "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi", "-i",
                    f"sine=frequency={hz}:duration=1.5", "-ar", "22050", "-ac", "1", "-c:a", "pcm_s16le", str(path)],
                   check=True, stdin=subprocess.DEVNULL)
    measured = pitch_hz(path)
    assert abs(measured - hz) < 8 and voice_range(measured) == heard


def test_film_review_findings_must_be_acknowledged():
    from app.video import review as rv
    from app.video.review import clip_flags, review_problem
    assert review_problem(NS(id="r0", output={})) is None                          # still films: no review
    rv._ACTIVE_FILM_REVIEWS.add("r1")
    try:
        assert "still running" in review_problem(NS(id="r1", output={"review": {"status": "running"}}))
    finally:
        rv._ACTIVE_FILM_REVIEWS.discard("r1")
    # "running" in the database but not running in this process: interrupted, can be acknowledged or re-run
    assert "did not finish" in review_problem(NS(id="r2", output={"review": {"status": "running"}}))
    found = NS(id="r3", output={"review": {"status": "done", "findings": ["L1: no one is seen speaking at 4.2 s"]}})
    assert "no one is seen speaking" in review_problem(found)
    assert review_problem(NS(id="r4", output={"review": {"status": "done", "findings": []}})) is None
    reject, notes = clip_flags({"people_start": 2, "people_middle": 2, "people_end": 2, "new_person_appears": False,
                                "same_faces": False}, planned=1)
    assert reject == ["a face changes during the clip"] and notes == ["the frame shows 2 people, the shot plans 1"]
