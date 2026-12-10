"""Phase 11.8: the contact sheet of a final render, and the approval gate that needs a person to have looked at it."""

import pytest

from app.editing import ffmpeg
from tests.test_audio import speech  # noqa: F401  (fixture)
from tests.test_final import ready_project, small_profiles  # noqa: F401  (fixture)
from tests.test_images_gpu import engines  # noqa: F401  (fixture)

TOOL = ffmpeg.discover()


def test_marks_name_what_the_viewer_sees():
    from app.editing.contact_sheet import marks_for
    timing = [{"shot_id": "S01-01", "start": 0, "end": 4, "motion": "video", "video_played": 2.0, "label": None},
              {"shot_id": "S01-02", "start": 4, "end": 8, "motion": "static", "label": None}]
    frozen = [{"from": 5.0, "to": 7.5}]
    lines = [{"at": 5.2, "speaker": "Keeper", "mode": "lipsync", "flags": ["a man is on screen"]}]
    clips = {"S01-01": {"flags": [], "contested": ["the picture changes sharply at 1.0 s"], "status": "checked"}}
    seg, marks = marks_for(1.0, timing, frozen, lines, clips, True)
    assert seg["shot_id"] == "S01-01" and any("disagreed" in m for m in marks)
    _, marks = marks_for(3.0, timing, frozen, lines, clips, True)
    assert "clip has ended - picture holds" in marks
    _, marks = marks_for(5.0, timing, frozen, lines, clips, True)
    assert {"frozen picture", "Keeper speaks over a still", "a man is on screen"} <= set(marks)
    assert any(m.startswith("still picture") for m in marks)
    _, marks = marks_for(5.0, timing, [], [], {}, False)      # a still-image film: stills are the design
    assert marks == []


@pytest.mark.skipif(not TOOL["available"], reason="FFmpeg not installed")
def test_contact_sheet_and_approval_gate(client, make_project, engines, speech):  # noqa: F811
    pid, tl = ready_project(client, make_project, "Contact sheet")
    client.post(f"/api/projects/{pid}/timeline/{tl['id']}/approve", json={"acknowledge_warnings": True})
    job = client.post(f"/api/projects/{pid}/timeline/{tl['id']}/final", json={"subtitles": "soft"}).json()
    job = next(r for r in client.get(f"/api/projects/{pid}/timeline").json()["renders"] if r["id"] == job["id"])
    assert job["status"] == "succeeded"

    sheet = client.get(f"/api/projects/{pid}/renders/{job['id']}/contact-sheet").json()
    total = round(job["output"]["duration"])
    assert abs(sheet["summary"]["total"] - total) <= 1 and sheet["reviewed_at"] is None
    first = sheet["seconds"][0]
    img = client.get(first["image"])
    assert img.status_code == 200 and img.headers["content-type"] == "image/jpeg" and img.content[:2] == b"\xff\xd8"
    again = client.get(f"/api/projects/{pid}/renders/{job['id']}/contact-sheet").json()   # cached, same frames
    assert again["seconds"][-1]["image"] == sheet["seconds"][-1]["image"]
    assert client.get(f"/api/renders/{job['id']}/contact/9999.jpg").status_code == 404

    # approval needs the contact sheet looked through, as well as the warnings acknowledged
    r = client.post(f"/api/projects/{pid}/renders/{job['id']}/approve", json={"acknowledge_warnings": True})
    assert r.status_code == 428 and "contact sheet" in r.json()["detail"]
    assert client.post(f"/api/projects/{pid}/renders/{job['id']}/full-review",
                       json={"confirmed": True, "watched_seconds": job["output"]["duration"]}).status_code == 200
    r = client.post(f"/api/projects/{pid}/renders/{job['id']}/approve",
                    json={"acknowledge_warnings": True, "contact_sheet_reviewed": True, "note": "Looked through"})
    assert r.status_code == 200 and r.json()["approved_at"]
    sheet = client.get(f"/api/projects/{pid}/renders/{job['id']}/contact-sheet").json()
    assert sheet["reviewed_at"] and sheet["reviewed_by_note"] == "Looked through"
