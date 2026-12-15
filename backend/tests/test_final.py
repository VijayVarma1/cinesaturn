"""Final film rendering + production QA (real FFmpeg, reduced resolution for speed)."""

import json
import subprocess

import pytest

from app.editing import ffmpeg, final
from tests.test_audio import approve_all_speech, speech  # noqa: F401  (fixture)
from tests.test_editing import project_with_images
from tests.test_images_gpu import engines  # noqa: F401  (fixture)

pytestmark = pytest.mark.skipif(not ffmpeg.discover()["available"], reason="FFmpeg not installed")


@pytest.fixture(autouse=True)
def small_profiles(monkeypatch):
    monkeypatch.setitem(final.PROFILES, "1080p", ("16:9", 320, 180))
    monkeypatch.setitem(final.PROFILES, "vertical_1080", ("9:16", 180, 320))


def ready_project(client, make_project, title, fmt="16:9"):
    pid, _ = project_with_images(client, make_project, title)
    tl = client.post(f"/api/projects/{pid}/timeline/generate", json={"format": fmt}).json()
    client.post(f"/api/projects/{pid}/audio/speech", json={})
    approve_all_speech(client, pid)
    mix = client.post(f"/api/projects/{pid}/audio/mix/generate").json()
    client.post(f"/api/projects/{pid}/audio/mix/{mix['id']}/render")
    client.post(f"/api/projects/{pid}/audio/mix/{mix['id']}/approve", json={"acknowledge_warnings": True})
    return pid, tl


def streams(path):
    out = subprocess.run([ffmpeg.discover()["ffprobe"], "-v", "error", "-show_streams", "-show_format", "-of", "json",
                          str(path)], capture_output=True, text=True).stdout
    return json.loads(out)


def test_final_requires_approved_timeline_and_mix(client, make_project, engines, speech):  # noqa: F811
    pid, tl = ready_project(client, make_project, "Gates")
    r = client.post(f"/api/projects/{pid}/timeline/{tl['id']}/final", json={})
    assert r.status_code == 409 and "approved timeline" in r.json()["detail"]
    client.post(f"/api/projects/{pid}/timeline/{tl['id']}/approve", json={"acknowledge_warnings": True})
    r = client.post(f"/api/projects/{pid}/timeline/{tl['id']}/final", json={"profile": "vertical_1080"})
    assert r.status_code == 422 and "9:16" in r.json()["detail"]


def test_final_render_qa_and_human_approval(client, make_project, engines, speech):  # noqa: F811
    from app.core.config import DATA_DIR
    from app.core.database import SessionLocal
    from app.models.editing import RenderJob

    pid, tl = ready_project(client, make_project, "Final")
    client.post(f"/api/projects/{pid}/timeline/{tl['id']}/approve", json={"acknowledge_warnings": True})
    r = client.post(f"/api/projects/{pid}/timeline/{tl['id']}/final",
                    json={"intro_text": "Cinesaturn test", "outro_text": "The end", "intro_seconds": 2, "outro_seconds": 2})
    assert r.status_code == 202, r.text
    job = next(j for j in client.get(f"/api/projects/{pid}/timeline").json()["renders"] if j["id"] == r.json()["id"])
    assert job["status"] == "succeeded", job["error"]
    qa = job["output"]["qa"]
    assert qa["passed"] and not qa["critical"], qa
    assert job["output"]["expected_duration"] == pytest.approx(tl["duration"] + 4, abs=0.01)
    with SessionLocal() as db:
        path = DATA_DIR / db.get(RenderJob, job["id"]).relative_path
    info = streams(path)
    assert {s["codec_type"] for s in info["streams"]} == {"video", "audio", "subtitle"}
    assert abs(float(info["format"]["duration"]) - job["output"]["expected_duration"]) < 0.15
    report = client.get(f"/api/renders/{job['id']}/qa.md").text
    assert "Production QA report" in report and "never approves" in report

    # automated QA never approves; a person does (warnings acknowledged) after watching the whole film
    assert job["approved_at"] is None
    r = client.post(f"/api/projects/{pid}/renders/{job['id']}/approve",
                    json={"acknowledge_warnings": True, "contact_sheet_reviewed": True})
    assert r.status_code == 428 and "complete final film" in r.json()["detail"]
    full = client.post(f"/api/projects/{pid}/renders/{job['id']}/full-review",
                       json={"confirmed": True, "watched_seconds": job["output"]["duration"]})
    assert full.status_code == 200, full.text
    r = client.post(f"/api/projects/{pid}/renders/{job['id']}/approve", json={"contact_sheet_reviewed": True})
    if qa["warnings"]:
        assert r.status_code == 428
        r = client.post(f"/api/projects/{pid}/renders/{job['id']}/approve",
                        json={"acknowledge_warnings": True, "contact_sheet_reviewed": True})
    assert r.status_code == 200 and r.json()["approved_at"]
    with SessionLocal() as db:
        from app.models import Project
        project = db.get(Project, pid)
        assert final.qa_passed_reason(db, project) is None and final.film_approved_reason(db, project) is None
    # tampering with the approved film is detected
    path.write_bytes(b"not a film")
    with SessionLocal() as db:
        from app.models import Project
        assert "missing or changed" in final.film_approved_reason(db, db.get(Project, pid))


def test_burned_subtitles_h265_and_retry(client, make_project, engines, speech):  # noqa: F811
    pid, tl = ready_project(client, make_project, "Burned")
    client.post(f"/api/projects/{pid}/timeline/{tl['id']}/approve", json={"acknowledge_warnings": True})
    if not ffmpeg.discover()["encoders"].get("libx265"):
        pytest.skip("libx265 not available")
    r = client.post(f"/api/projects/{pid}/timeline/{tl['id']}/final", json={"codec": "h265", "subtitles": "burned"})
    job = next(j for j in client.get(f"/api/projects/{pid}/timeline").json()["renders"] if j["id"] == r.json()["id"])
    assert job["status"] == "succeeded", job["error"]
    assert job["output"]["video"]["codec_name"] == "hevc"
    assert client.post(f"/api/projects/{pid}/renders/{job['id']}/retry").status_code == 409   # only failed ones


def test_qa_flags_unintended_black_and_silence(tmp_path):
    tool = ffmpeg.discover()
    out = tmp_path / "bad.mp4"
    subprocess.run([tool["path"], "-v", "error", "-y", "-f", "lavfi", "-i",
                    "color=c=red:s=160x90:r=24:d=2,format=yuv420p[a];color=c=black:s=160x90:r=24:d=2[b];"
                    "color=c=red:s=160x90:r=24:d=2[c];[a][b][c]concat=n=3", "-f", "lavfi", "-i",
                    "anullsrc=r=48000:cl=stereo", "-t", "6", "-c:v", "libx264", "-c:a", "aac", "-shortest", str(out)],
                   check=True)
    timing = [{"shot_id": f"S{i}", "start": i * 2.0, "end": i * 2.0 + 2, "motion": "zoom_in", "label": None}
              for i in range(3)]
    content = {"clips": [{"transition": "cut", "transition_duration": 0.75}] * 3, "fade_in": False, "fade_out": False}
    settings = {"width": 160, "height": 90, "fps": 24}
    qa = final.production_qa(tool, out, settings, 6.0, timing, content, [(1.0, 5.0, "L1")], False)
    by = {c["check"]: c for c in qa["checks"]}
    assert not by["no unintended black frames"]["passed"] and by["no unintended black frames"]["at"]
    assert not by["audio not silent"]["passed"] and not qa["passed"]
    assert by["dimensions"]["passed"] and by["frame rate"]["passed"]
    assert any("Check the shots" in r for r in qa["recommendations"])
