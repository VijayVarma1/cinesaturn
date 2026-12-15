"""
Final-film approval: Render -> automated QA -> full-film playback -> full-film review confirmation -> Approve Final
Film -> complete Render & export. Includes a defect found during acceptance on a real project: for an animated film the
spoken-line film review was left "running" for ever (DetachedInstanceError in run_final), which hid the approval.
"""

import pytest
from sqlalchemy import select

from app.editing import ffmpeg, final
from tests.test_audio import approve_all_speech, speech  # noqa: F401  (fixture)
from tests.test_final import ready_project
from tests.test_images_gpu import engines  # noqa: F401  (fixture)

pytestmark = pytest.mark.skipif(not ffmpeg.discover()["available"], reason="FFmpeg not installed")


@pytest.fixture(autouse=True)
def small_profiles(monkeypatch):
    monkeypatch.setitem(final.PROFILES, "1080p", ("16:9", 320, 180))


def rendered(client, make_project, title):
    pid, tl = ready_project(client, make_project, title)
    client.post(f"/api/projects/{pid}/timeline/{tl['id']}/approve", json={"acknowledge_warnings": True})
    return pid, tl, render(client, pid, tl)


def render(client, pid, tl):
    r = client.post(f"/api/projects/{pid}/timeline/{tl['id']}/final", json={})
    assert r.status_code == 202, r.text
    return view(client, pid, r.json()["id"])


def view(client, pid, rid):
    return next(j for j in client.get(f"/api/projects/{pid}/timeline").json()["renders"] if j["id"] == rid)


def watch(client, pid, job, share=1.0):
    return client.post(f"/api/projects/{pid}/renders/{job['id']}/full-review",
                       json={"confirmed": True, "watched_seconds": job["output"]["duration"] * share})


def approve(client, pid, job):
    return client.post(f"/api/projects/{pid}/renders/{job['id']}/approve",
                       json={"acknowledge_warnings": True, "contact_sheet_reviewed": True})


def complete_earlier_stages(pid):
    """Mark every stage before final_export done in the database (their own gates are tested elsewhere)."""
    from app.core.database import SessionLocal
    from app.models import ProjectStage
    with SessionLocal() as db:
        for st in db.scalars(select(ProjectStage).where(ProjectStage.project_id == pid)):
            if st.stage_key != "final_export":
                st.status = "approved" if st.requires_approval else "completed"
        db.commit()


def test_animated_film_review_starts_and_finishes(client, make_project, engines, speech, monkeypatch):  # noqa: F811
    """The acceptance defect: with an animated film, run_final read the job after its session closed and crashed, so
    the review stayed "running" and the approve button never appeared."""
    from app.video import review
    monkeypatch.setattr(review, "needs_review", lambda db, project: True)
    pid, tl, job = rendered(client, make_project, "Animated Review")
    assert job["status"] == "succeeded"
    assert job["output"]["review"]["status"] == "done", job["output"].get("review")
    assert job["approval_state"] == "awaiting_full_review"


def test_failed_or_interrupted_review_is_reported_and_can_be_rerun(client, make_project, engines, speech, monkeypatch):  # noqa: F811
    from app.core.database import SessionLocal
    from app.editing.render import recover_interrupted
    from app.models.editing import RenderJob
    from app.video import review
    monkeypatch.setattr(review, "needs_review", lambda db, project: True)
    monkeypatch.setattr(review, "_film_review", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("vision model offline")))
    pid, tl, job = rendered(client, make_project, "Review Fails")
    assert job["output"]["review"]["status"] == "failed" and "vision model offline" in job["output"]["review"]["error"]
    assert watch(client, pid, job).status_code == 200
    r = client.post(f"/api/projects/{pid}/renders/{job['id']}/approve", json={"contact_sheet_reviewed": True})
    assert r.status_code == 428 and "did not finish" in r.json()["detail"]

    # a review left "running" by a closed app is interrupted (not stuck) and recovered at start-up
    with SessionLocal() as db:
        row = db.get(RenderJob, job["id"])
        row.output = {**row.output, "review": {"status": "running"}}
        db.commit()
    assert view(client, pid, job["id"])["output"]["review"]["status"] == "interrupted"
    with SessionLocal() as db:
        recover_interrupted(db)
        assert db.get(RenderJob, job["id"]).output["review"]["status"] == "interrupted"

    monkeypatch.undo()
    monkeypatch.setitem(final.PROFILES, "1080p", ("16:9", 320, 180))
    monkeypatch.setattr(review, "needs_review", lambda db, project: True)
    r = client.post(f"/api/projects/{pid}/renders/{job['id']}/film-review")
    assert r.status_code == 202, r.text
    assert view(client, pid, job["id"])["output"]["review"]["status"] == "done"


def test_approval_sequence_and_record(client, make_project, engines, speech):  # noqa: F811
    pid, tl, job = rendered(client, make_project, "Approval Sequence")
    assert job["output"]["qa"]["passed"] and job["render_version"] == 1 and job["is_latest_final"]
    assert job["approval_state"] == "awaiting_full_review" and job["approved_at"] is None

    # contact-sheet review is recorded on its own and does not count as watching the film
    r = client.post(f"/api/projects/{pid}/renders/{job['id']}/contact-sheet-review", json={"reviewed": True, "note": "Frames ok"})
    assert r.status_code == 200 and r.json()["output"]["contact_sheet_review"]["note"] == "Frames ok"
    assert r.json()["approval_state"] == "awaiting_full_review"
    r = approve(client, pid, job)
    assert r.status_code == 428 and "complete final film" in r.json()["detail"]
    assert view(client, pid, job["id"])["approved_at"] is None           # a refused approval reports no success

    # half the film watched is not a full-film review; confirmation is required
    r = watch(client, pid, job, share=0.5)
    assert r.status_code == 422 and "50%" in r.json()["detail"]
    r = client.post(f"/api/projects/{pid}/renders/{job['id']}/full-review",
                    json={"confirmed": False, "watched_seconds": job["output"]["duration"]})
    assert r.status_code == 422
    r = watch(client, pid, job)
    assert r.status_code == 200
    reviewed = r.json()
    assert reviewed["output"]["full_review"]["coverage"] == 1.0
    assert "watched the complete final film" in reviewed["output"]["full_review"]["statement"]
    assert reviewed["approved_at"] is None and reviewed["approval_state"] == "ready_for_approval"   # review != approval

    r = approve(client, pid, job)
    assert r.status_code == 200, r.text
    film = r.json()
    approval = film["output"]["approval"]
    assert film["approval_state"] == "approved" and film["approved_at"] == approval["approved_at"]
    assert approval["project_id"] == pid and approval["render_id"] == job["id"] and approval["render_version"] == 1
    assert approval["sha256"] == job["output"]["sha256"] and approval["reviewer"]["account"]
    assert approval["qa"]["passed"] and approval["qa"]["critical"] == 0
    assert approval["provenance"]["timeline_version"] == tl["version"] and approval["provenance"]["audio_mix_version"]
    assert approval["full_review"]["confirmed_at"] and approval["contact_sheet_review"]["note"] == "Frames ok"
    assert len(film["output"]["approval_history"]) == 1


def test_critical_qa_blocks_approval(client, make_project, engines, speech):  # noqa: F811
    from app.core.database import SessionLocal
    from app.models.editing import RenderJob
    pid, tl, job = rendered(client, make_project, "Critical QA")
    with SessionLocal() as db:
        row = db.get(RenderJob, job["id"])
        row.output = {**row.output, "qa": {**row.output["qa"], "passed": False, "critical": ["Audio is silent."]}}
        db.commit()
    assert view(client, pid, job["id"])["approval_state"] == "qa_failed"
    assert watch(client, pid, job).status_code == 200
    r = approve(client, pid, job)
    assert r.status_code == 409 and "critical problems" in r.json()["detail"]
    assert view(client, pid, job["id"])["approved_at"] is None


def test_stage_11_completes_and_project_reaches_100(client, make_project, engines, speech):  # noqa: F811
    pid, tl, job = rendered(client, make_project, "Stage Eleven")
    complete_earlier_stages(pid)
    assert client.patch(f"/api/projects/{pid}/stages/final_export", json={"status": "in_progress"}).status_code == 200
    r = client.patch(f"/api/projects/{pid}/stages/final_export", json={"status": "completed"})
    assert r.status_code == 409 and "no final film approved after watching it" in r.json()["detail"]
    watch(client, pid, job)
    assert approve(client, pid, job).status_code == 200
    r = client.patch(f"/api/projects/{pid}/stages/final_export", json={"status": "completed"})
    assert r.status_code == 200, r.text
    stages = client.get(f"/api/projects/{pid}/stages").json()
    assert stages["progress"] == 100
    final_stage = next(s for s in stages["stages"] if s["key"] == "final_export")
    assert final_stage["status"] == "completed"
    assert client.get(f"/api/projects/{pid}").json()["status"] == "Completed"
    # reopening the stage takes the project out of "Completed" (the pipeline's other rules stay in force)
    assert client.patch(f"/api/projects/{pid}/stages/final_export", json={"status": "in_progress"}).status_code == 200
    assert client.get(f"/api/projects/{pid}").json()["status"] == "In production"


def test_new_render_needs_its_own_review_and_approval(client, make_project, engines, speech):  # noqa: F811
    from app.core.database import SessionLocal
    from app.models import Project
    pid, tl, first = rendered(client, make_project, "Two Renders")
    watch(client, pid, first)
    assert approve(client, pid, first).status_code == 200
    second = render(client, pid, tl)
    assert second["render_version"] == 2 and second["approval_state"] == "awaiting_full_review"
    old = view(client, pid, first["id"])
    assert old["approval_state"] == "approval_invalidated" and old["output"]["approval"]["render_version"] == 1
    with SessionLocal() as db:
        reason = final.film_approved_reason(db, db.get(Project, pid))
    assert "render v2" in reason and "do not carry over" in reason
    # the old render cannot be re-approved or reviewed while a newer one exists
    r = approve(client, pid, first)
    assert r.status_code == 409 and "newer final render" in r.json()["detail"]
    assert watch(client, pid, first).status_code == 409

    watch(client, pid, second)
    assert approve(client, pid, second).status_code == 200
    old = view(client, pid, first["id"])
    assert old["approved_at"] is None
    assert old["output"]["approval"]["superseded_by"] == second["id"]          # history kept and identifiable
    assert old["output"]["approval"]["render_id"] == first["id"]
    with SessionLocal() as db:
        assert final.film_approved_reason(db, db.get(Project, pid)) is None
        assert final.approved_film(db, db.get(Project, pid)).id == second["id"]


def test_approval_survives_a_restart(client, make_project, engines, speech):  # noqa: F811
    import main
    from fastapi.testclient import TestClient
    pid, tl, job = rendered(client, make_project, "Restart Approval")
    watch(client, pid, job)
    assert approve(client, pid, job).status_code == 200
    with TestClient(main.app) as fresh:
        again = next(j for j in fresh.get(f"/api/projects/{pid}/timeline").json()["renders"] if j["id"] == job["id"])
    assert again["approval_state"] == "approved" and again["output"]["approval"]["render_id"] == job["id"]


def test_legacy_approval_records_remain_valid(client, make_project, engines, speech):  # noqa: F811
    """Approvals stored before this change (approved_at only) still count and stay readable."""
    from app.core.database import SessionLocal
    from app.models import Project
    from app.models.editing import RenderJob
    pid, tl, job = rendered(client, make_project, "Legacy Approval")
    with SessionLocal() as db:
        row = db.get(RenderJob, job["id"])
        row.output = {**row.output, "approved_at": "2026-12-01T10:00:00+00:00", "contact_sheet_reviewed_at": "2026-12-01T09:59:00+00:00"}
        db.commit()
        assert final.film_approved_reason(db, db.get(Project, pid)) is None
    legacy = view(client, pid, job["id"])
    assert legacy["approval_state"] == "approved" and legacy["approved_at"] == "2026-12-01T10:00:00+00:00"
    # a newer approval keeps the legacy one as history
    second = render(client, pid, tl)
    watch(client, pid, second)
    assert approve(client, pid, second).status_code == 200
    old = view(client, pid, job["id"])["output"]["approval"]
    assert old["legacy"] is True and old["approved_at"] == "2026-12-01T10:00:00+00:00" and old["superseded_by"] == second["id"]
