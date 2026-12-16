"""Shared progress view over real job records: batches, measured percentages, stages, failure, cancel, backup."""
import uuid
from datetime import timedelta

import pytest

from app.core.database import SessionLocal
from app.editing import ffmpeg
from app.models import GenerationJob, RenderJob
from app.models.project import utc_now
from app.progress import service
from tests.test_editing import project_with_images
from tests.test_images_gpu import engines  # noqa: F401  (fixture)

HAS_FFMPEG = ffmpeg.discover()["available"]


def _jobs(client):
    return client.get("/api/jobs").json()


def _job(pid, task, status, minutes_ago=0.0, took=None, **kw):
    now = utc_now() - timedelta(minutes=minutes_ago)
    started = now if status != "queued" else None
    finished = (now + timedelta(seconds=took)) if took is not None else None
    return GenerationJob(id=str(uuid.uuid4()), project_id=pid, task=task, provider_id="comfyui", model_id="m",
                         status=status, created_at=now, started_at=started, finished_at=finished, **kw)


def test_queued_single_job_is_indeterminate(client, make_project):
    pid = make_project(title="Progress queued")["id"]
    with SessionLocal() as db:
        db.add(_job(pid, "screenplay", "queued"))
        db.commit()
    e = next(j for j in _jobs(client)["items"] if j["project_id"] == pid)
    assert e["status"] == "queued" and e["percent"] is None and e["module"] == "Screenplay Studio"
    assert e["active"] and e["target"] == {"page": "screenplay", "project_id": pid}


def test_batch_progress_is_counted_from_finished_items(client, make_project):
    pid = make_project(title="Progress batch")["id"]
    with SessionLocal() as db:
        t0 = utc_now() - timedelta(minutes=2)
        batch = []
        for i, st in enumerate(("succeeded", "succeeded", "running", "queued", "queued")):
            j = GenerationJob(id=str(uuid.uuid4()), project_id=pid, task="storyboard_image", provider_id="comfyui",
                              model_id="m", status=st, created_at=t0 + timedelta(seconds=i),
                              request={"shot_id": f"S{i}"})
            if st == "succeeded":
                j.started_at, j.finished_at = t0 + timedelta(seconds=10 * i), t0 + timedelta(seconds=10 * i + 30)
            elif st == "running":
                j.started_at = utc_now()
            batch.append(j)
        db.add_all(batch)
        db.commit()
    e = next(j for j in _jobs(client)["items"] if j["project_id"] == pid)
    assert e["status"] == "processing" and e["done"] == 2 and e["total"] == 5 and e["percent"] == 40.0
    assert e["stage"] == "Image generation: item 3 of 5"
    assert e["eta_s"] == 90                                  # 2 measured items x 30 s average x 3 remaining
    assert [i["status"] for i in e["items"]] == ["succeeded", "succeeded", "running", "queued", "queued"]
    with SessionLocal() as db:                               # the rest fails: the batch reports it honestly
        for j in db.query(GenerationJob).filter(GenerationJob.project_id == pid, GenerationJob.status != "succeeded"):
            j.status, j.finished_at, j.error_message = "failed", utc_now(), "GPU out of memory"
        db.commit()
    e = next(j for j in _jobs(client)["items"] if j["project_id"] == pid)
    assert e["status"] == "completed" and e["stage"] == "Completed (3 of 5 failed)" and not e["active"]
    assert e["error"] == "GPU out of memory" and e["partial"] == "2 item(s) were saved" and e["retry"]


def test_single_running_job_has_no_invented_percentage_and_stalls_are_flagged(client, make_project):
    pid = make_project(title="Progress single")["id"]
    with SessionLocal() as db:
        db.add(_job(pid, "production_plan", "running", minutes_ago=20))
        db.commit()
    e = next(j for j in _jobs(client)["items"] if j["project_id"] == pid)
    assert e["status"] == "processing" and e["percent"] is None and e["eta_s"] is None
    assert e["stalled"] is True and e["elapsed_s"] >= 20 * 60 - 5


def test_concurrent_jobs_and_old_history(client, make_project):
    pid = make_project(title="Progress concurrent")["id"]
    with SessionLocal() as db:
        db.add_all([_job(pid, "speech", "running"), _job(pid, "storyboard", "running"),
                    _job(pid, "screenplay", "succeeded", minutes_ago=300, took=5)])   # finished long ago: hidden
        db.commit()
    mine = [j for j in _jobs(client)["items"] if j["project_id"] == pid]
    assert {j["operation"] for j in mine} == {"Speech generation", "Storyboard scenes"}
    assert all(j["active"] for j in mine)


@pytest.mark.skipif(not HAS_FFMPEG, reason="FFmpeg not installed")
def test_real_render_reports_measured_stages_and_never_100_before_verification(client, make_project, engines,  # noqa: F811
                                                                                monkeypatch):
    from app.editing import render
    pid, _ = project_with_images(client, make_project, "Progress render")
    tl = client.post(f"/api/projects/{pid}/timeline/generate", json={"format": "16:9"}).json()
    seen = []

    def snap():
        with SessionLocal() as db:
            e = next((j for j in service.jobs(db)["items"] if j["source"] == "render" and j["project_id"] == pid), None)
        if e:
            seen.append((e["status"], e["stage"], e["percent"]))

    real_stage, real_run = render.set_stage, render.ffmpeg.run

    def stage(db, job, name):
        real_stage(db, job, name)
        snap()

    def run(args, expected, progress, register=None):
        def wrapped(v):
            progress(v)
            snap()
        return real_run(args, expected, wrapped, register=register)
    monkeypatch.setattr(render, "set_stage", stage)
    monkeypatch.setattr(render.ffmpeg, "run", run)
    assert client.post(f"/api/projects/{pid}/timeline/{tl['id']}/render", json={}).status_code == 202
    stages = [s for _, s, _ in seen]
    assert stages[0] == "Preparing timeline" and "Resolving media" in stages and "Encoding video" in stages
    assert stages[-1] == "Verifying the final file"
    encoded = [p for st, s, p in seen if s == "Encoding video" and p is not None]
    assert encoded and all(0 <= p < 100 for p in encoded) and encoded == sorted(encoded)   # measured, monotonic
    assert all(p is None or p < 100 for _, _, p in seen)                                    # never 100 while running
    e = next(j for j in _jobs(client)["items"] if j["source"] == "render" and j["project_id"] == pid)
    assert e["status"] == "completed" and e["percent"] == 100.0 and e["result"].endswith(".mp4")


def test_failed_render_names_its_stage_and_cancel_goes_to_the_backend(client, make_project):
    pid = make_project(title="Progress render fail")["id"]
    with SessionLocal() as db:
        failed = RenderJob(id=str(uuid.uuid4()), project_id=pid, timeline_id=1, kind="final", status="failed",
                           error="disk full", output={"stage": "encoding"}, finished_at=utc_now())
        queued = RenderJob(id=str(uuid.uuid4()), project_id=pid, timeline_id=1, kind="preview", status="queued")
        db.add_all([failed, queued])
        db.commit()
        fid, qid = failed.id, queued.id
    items = {j["id"]: j for j in _jobs(client)["items"]}
    f = items[f"render:{fid}"]
    assert f["status"] == "failed" and f["stage"] == "Failed while encoding video" and f["error"] == "disk full"
    assert f["retry"] and f["partial"] and not f["can_cancel"]
    q = items[f"render:{qid}"]
    assert q["status"] == "queued" and q["can_cancel"]
    r = client.post(f"/api/jobs/render:{qid}/cancel").json()["job"]
    assert r["status"] == "cancelled"                        # state comes from the backend after cancellation
    assert client.post(f"/api/jobs/render:{qid}/cancel").status_code == 409     # already cancelled
    assert client.post("/api/jobs/ai:whatever/cancel").status_code == 409       # no real cancel: refused


def test_backup_reports_measured_bytes(client, monkeypatch):
    from app.production import service as prod
    seen = []
    real = prod._bp

    def spy(**kw):
        real(**kw)
        if prod.BACKUP_PROGRESS.get("stage") == "writing":
            with SessionLocal() as db:
                e = next(j for j in service.jobs(db)["items"] if j["source"] == "backup")
            seen.append(e)
    monkeypatch.setattr(prod, "_bp", spy)
    assert client.post("/api/system/backups", json={"note": "progress test"}).status_code == 202
    e = next(j for j in _jobs(client)["items"] if j["source"] == "backup")
    assert e["status"] == "completed" and e["percent"] == 100.0 and e["unit"] == "bytes"
    assert seen and all(x["status"] == "processing" and (x["percent"] is None or x["percent"] < 100) for x in seen)
    assert seen[-1]["done"] >= seen[0]["done"]
