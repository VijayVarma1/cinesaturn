"""Shared progress view.

No second job system: every entry is read from records the studio already keeps (AI jobs, renders, Voice Studio
generations, design artwork, the backup task, the Piper install task, image-model validation, ComfyUI start-up).
Each entry uses one vocabulary:

    queued, starting, preparing, processing, validating, finalising, completed, failed, cancelled

Percentages are reported only from measured work units (images done of a batch, encoded seconds of a film, bytes
written to a backup or downloaded, speech segments). Where nothing is measurable the percentage is null and the
interface shows an indeterminate bar. 100 % is reported only for a completed operation (renders reach it only after
their output has been written and verified). A remaining-time estimate is given only from a measured rate.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.models import DesignArtwork, DesignDocument, GenerationJob, Project, RenderJob, VoiceStudioAsset
from app.models.project import utc_now

RECENT_MINUTES = 60
BATCH_GAP_S = 10          # AI jobs of one project and task created within this gap of each other form one batch
STALL_S = 15 * 60         # no measurable change for this long on a running job: flagged (never auto-failed)
TASKS = {
    "creative_concept": ("Concept generation", "AI Director", "ai-director"),
    "production_plan": ("Production plan", "AI Director", "ai-director"),
    "screenplay": ("Screenplay scenes", "Screenplay Studio", "screenplay"),
    "storyboard": ("Storyboard scenes", "Storyboards", "storyboard"),
    "visual_identity": ("Visual identities", "Storyboards", "storyboard"),
    "storyboard_image": ("Image generation", "Image Studio", "images"),
    "image_understanding": ("Automatic image checks", "Image Studio", "images"),
    "shot_video": ("Video generation", "Video Studio", "video"),
    "shot_lipsync": ("Lip-sync clips", "Video Studio", "video"),
    "speech": ("Speech generation", "Audio Studio", "audio"),
    "lfi_evidence": ("Evidence extraction", "LFI workspace", "lfi"),
    "lfi_narrative": ("Investigation narrative", "LFI workspace", "lfi"),
}
SKIP_TASKS = {"diagnostic", "voice_generation", "voice_studio"}   # voice is shown from its own segment record
RENDER_STAGES = {
    "preparing": ("preparing", "Preparing timeline"), "resolving": ("preparing", "Resolving media"),
    "encoding": ("processing", "Encoding video"), "writing": ("finalising", "Writing output"),
    "verifying": ("validating", "Verifying the final file"),
}


def _aware(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _iso(dt: datetime | None) -> str | None:
    dt = _aware(dt)
    return dt.isoformat() if dt else None


def _entry(**kw) -> dict:
    now = utc_now()
    started = _aware(kw.get("started_at"))
    finished = _aware(kw.get("finished_at"))
    elapsed = ((finished or now) - started).total_seconds() if started else None
    e = {"id": kw["id"], "source": kw["source"], "project_id": kw.get("project_id"), "project": kw.get("project", ""),
         "operation": kw["operation"], "module": kw["module"], "status": kw["status"], "stage": kw.get("stage", ""),
         "percent": kw.get("percent"), "done": kw.get("done"), "total": kw.get("total"), "unit": kw.get("unit", ""),
         "started_at": _iso(started), "updated_at": _iso(kw.get("updated_at")), "finished_at": _iso(finished),
         "elapsed_s": round(elapsed, 1) if elapsed is not None else None, "eta_s": kw.get("eta_s"),
         "error": kw.get("error"), "result": kw.get("result"), "can_cancel": kw.get("can_cancel", False),
         "retry": kw.get("retry"), "partial": kw.get("partial"), "items": kw.get("items", []),
         "stalled": False, "target": kw.get("target") or {"page": "dashboard", "project_id": kw.get("project_id")}}
    e["active"] = e["status"] not in ("completed", "failed", "cancelled")
    upd = _aware(kw.get("updated_at")) or started
    if e["active"] and e["status"] != "queued" and upd and (now - upd).total_seconds() > STALL_S:
        e["stalled"] = True
    return e


def _rate_eta(done: float | None, total: float | None, started: datetime | None) -> float | None:
    """Remaining seconds from the measured rate so far; None until at least 5 % is measured."""
    if not done or not total or not started or done >= total or done / total < 0.05:
        return None
    elapsed = (utc_now() - _aware(started)).total_seconds()
    return round(elapsed * (total - done) / done) if elapsed > 0 else None


# ---------------------------------------------------------------- sources

def _ai_jobs(db: Session, projects: dict, since: datetime) -> list[dict]:
    voice_jobs = set(db.scalars(select(VoiceStudioAsset.job_id).where(VoiceStudioAsset.job_id.is_not(None))))
    active = list(db.scalars(select(GenerationJob).where(GenerationJob.status.in_(("queued", "running")))))
    keys = {(j.project_id, j.task) for j in active}
    jobs = list(db.scalars(select(GenerationJob).where(or_(GenerationJob.created_at >= since,
                                                           GenerationJob.status.in_(("queued", "running"))))
                           .order_by(GenerationJob.created_at)))
    if keys:   # include the finished members of an active batch even if it started before the window
        earliest = min(j.created_at for j in active) - timedelta(seconds=BATCH_GAP_S)
        jobs = list(db.scalars(select(GenerationJob).where(GenerationJob.created_at >= min(since, earliest))
                               .order_by(GenerationJob.created_at)))
    groups: dict[tuple, list[list[GenerationJob]]] = {}
    for j in jobs:
        if j.task in SKIP_TASKS or j.id in voice_jobs:
            continue
        clusters = groups.setdefault((j.project_id, j.task), [])
        if clusters and (j.created_at - clusters[-1][-1].created_at).total_seconds() <= BATCH_GAP_S:
            clusters[-1].append(j)
        else:
            clusters.append([j])
    out = []
    for (pid, task), clusters in groups.items():
        label, module, page = TASKS.get(task, (task.replace("_", " ").capitalize(), "Studio", "dashboard"))
        for batch in clusters:
            total = len(batch)
            ok = sum(1 for j in batch if j.status == "succeeded")
            bad = sum(1 for j in batch if j.status == "failed")
            running = sum(1 for j in batch if j.status == "running")
            finished = ok + bad
            last = max((j.finished_at for j in batch if j.finished_at), default=None)
            if finished == total and (last is None or _aware(last) < _aware(since)):
                continue                                         # old history
            if running:
                status = "processing"
                stage = (f"{label}: item {finished + 1} of {total}" if total > 1 else f"{label} in progress")
            elif finished < total:
                status, stage = "queued", ("Waiting for the GPU or the model" if finished == 0 else
                                           f"{finished} of {total} done; next item queued")
            elif bad == total:
                status, stage = "failed", "Failed"
            else:
                status, stage = "completed", "Completed" + (f" ({bad} of {total} failed)" if bad else "")
            started = min((j.started_at for j in batch if j.started_at), default=None)
            durations = [(j.finished_at - j.started_at).total_seconds() for j in batch
                         if j.finished_at and j.started_at and j.status == "succeeded"]
            eta = (round(sum(durations) / len(durations) * (total - finished))
                   if status in ("processing", "queued") and len(durations) >= 2 and total > finished else None)
            err = next((j.error_message for j in reversed(batch) if j.status == "failed" and j.error_message), None)
            p = projects.get(pid)
            out.append(_entry(
                id=f"ai:{batch[0].id}", source="ai", project_id=pid, project=p.title if p else "",
                operation=label, module=module, status=status, stage=stage,
                percent=round(100 * finished / total, 1) if total > 1 else (100.0 if status == "completed" else None),
                done=finished, total=total, unit="items", started_at=started or batch[0].created_at,
                updated_at=max([x for j in batch for x in (j.finished_at, j.started_at) if x] or [batch[0].created_at]),
                finished_at=last if status in ("completed", "failed") else None, eta_s=eta, error=err,
                retry="Retry from the studio" if bad else None,
                partial=f"{ok} item(s) were saved" if bad and ok else None,
                items=[{"label": (j.request or {}).get("shot_id") or f"item {i + 1}", "status": j.status}
                       for i, j in enumerate(batch[:60])] if total > 1 else [],
                target={"page": page, "project_id": pid}))
    return out


def _renders(db: Session, projects: dict, since: datetime) -> list[dict]:
    out = []
    for r in db.scalars(select(RenderJob).where(or_(RenderJob.status.in_(("queued", "running")),
                                                    RenderJob.finished_at >= since))):
        final = r.kind == "final"
        stage_key = (r.output or {}).get("stage")
        what = "Final film render" if final else ("Scene preview render" if r.scene is not None else "Preview render")
        percent, eta = None, None
        if r.status == "queued":
            status, stage = "queued", "Waiting for the previous render to finish"
        elif r.status == "running":
            status, stage = RENDER_STAGES.get(stage_key, ("starting", "Starting"))
            if stage_key == "encoding":
                measured = min((r.progress or 0) / (0.9 if final else 1.0), 0.99)   # never 100 % before verification
                percent = round(100 * measured, 1)
                eta = _rate_eta(measured, 1.0, r.started_at)
        elif r.status == "succeeded":
            status, stage, percent = "completed", "Rendered and verified", 100.0
        elif r.status == "cancelled":
            status, stage = "cancelled", "Cancelled; the partial file was removed"
        else:
            status = "failed"
            stage = "Failed while " + RENDER_STAGES.get(stage_key, ("", "starting"))[1].lower()
        p = projects.get(r.project_id)
        out.append(_entry(
            id=f"render:{r.id}", source="render", project_id=r.project_id, project=p.title if p else "",
            operation=what, module="Editing Studio", status=status, stage=stage, percent=percent,
            done=None, total=None, unit="", started_at=r.started_at or r.created_at,
            updated_at=r.started_at, finished_at=r.finished_at, eta_s=eta, error=r.error if r.status == "failed" else None,
            can_cancel=r.status in ("queued", "running"), retry="Retry from Editing Studio" if r.status == "failed" else None,
            partial="No partial output is kept" if r.status in ("failed", "cancelled") else None,
            result=r.relative_path.rsplit("/", 1)[-1] if r.status == "succeeded" and r.relative_path else None,
            target={"page": "editing", "project_id": r.project_id}))
    return out


def _voice(db: Session, projects: dict, since: datetime) -> list[dict]:
    out = []
    for a in db.scalars(select(VoiceStudioAsset).where(or_(VoiceStudioAsset.status.in_(("queued", "generating")),
                                                           VoiceStudioAsset.updated_at >= since))):
        segs = a.segments or []
        total = len(segs)
        done = sum(1 for s in segs if s.get("status") == "done")
        status = {"queued": "queued", "generating": "processing", "ready": "completed", "failed": "failed",
                  "cancelled": "cancelled"}.get(a.status, "processing")
        p = projects.get(a.project_id)
        out.append(_entry(
            id=f"voice:{a.id}", source="voice", project_id=a.project_id, project=p.title if p else "",
            operation="Voice generation" + (f": {a.title}" if a.title else ""), module="Voice Studio", status=status,
            stage={"queued": "Waiting for the voice engine", "processing": f"Speaking segment {min(done + 1, total)} "
                   f"of {total}", "completed": "Completed", "failed": "Failed", "cancelled": "Cancelled"}[status],
            percent=round(100 * done / total, 1) if total and status != "completed" else (100.0 if status == "completed"
                                                                                       else None),
            done=done, total=total, unit="segments", started_at=a.created_at, updated_at=a.updated_at,
            finished_at=a.updated_at if status not in ("queued", "processing") else None,
            eta_s=_rate_eta(done, total, a.created_at) if status == "processing" and done >= 2 else None,
            error=a.error or None, can_cancel=status in ("queued", "processing"),
            partial=f"{done} of {total} segment(s) were made" if status in ("failed", "cancelled") and done else None,
            target={"page": "voice", "project_id": None}))
    return out


def _designs(db: Session, since: datetime) -> list[dict]:
    out = []
    for art in db.scalars(select(DesignArtwork).where(or_(DesignArtwork.status.in_(("queued", "running")),
                                                          DesignArtwork.finished_at >= since))):
        d = db.get(DesignDocument, art.design_id)
        status = {"queued": "queued", "running": "processing", "succeeded": "completed", "failed": "failed"}.get(
            art.status, "processing")
        out.append(_entry(
            id=f"design:{art.id}", source="design", project_id=d.project_id if d else None,
            operation="Poster artwork" + (f": {d.title}" if d else ""), module="Poster & Banner Studio", status=status,
            stage={"queued": "Waiting for the GPU", "processing": "Generating artwork (no measurable progress)",
                   "completed": "Completed", "failed": "Failed"}[status],
            percent=100.0 if status == "completed" else None, started_at=art.created_at, updated_at=art.finished_at,
            finished_at=art.finished_at, error=art.error or None, target={"page": "posters", "project_id": None}))
    return out


def _system(since: datetime) -> list[dict]:
    out = []
    from app.production.service import BACKUP_PROGRESS as bp
    if bp:
        state = bp.get("state")
        status = {"running": {"preparing": "preparing", "snapshot": "preparing", "writing": "processing",
                              "finalising": "finalising"}.get(bp.get("stage"), "processing"),
                  "completed": "completed", "failed": "failed"}.get(state, "processing")
        finished = datetime.fromisoformat(bp["finished"]) if bp.get("finished") else None
        if status in ("completed", "failed") and finished and _aware(finished) < _aware(since):
            pass
        else:
            done, total = bp.get("done_bytes") or 0, bp.get("total_bytes")
            out.append(_entry(
                id=f"backup:{bp.get('started')}", source="backup", operation="Studio backup", module="Settings",
                status=status, stage={"preparing": "Measuring data and copying the database",
                                      "processing": "Writing files into the backup",
                                      "finalising": "Writing the manifest", "completed": f"Saved {bp.get('result')}",
                                      "failed": "Failed"}[status],
                percent=(100.0 if status == "completed" else
                         round(min(99.0, 100 * done / total), 1) if total and status == "processing" else None),
                done=done, total=total, unit="bytes", started_at=datetime.fromisoformat(bp["started"]),
                updated_at=datetime.fromisoformat(bp["updated"]), finished_at=finished,
                eta_s=_rate_eta(done, total, datetime.fromisoformat(bp["started"])) if status == "processing" else None,
                error=bp.get("error"), target={"page": "settings", "project_id": None}))
    try:
        from app.voice import piper
        t = piper.task()
        if t:
            status = {"running": "processing", "done": "completed", "failed": "failed"}.get(t.get("state"), "processing")
            started = datetime.fromtimestamp(t["started"], timezone.utc) if t.get("started") else None
            finished = datetime.fromtimestamp(t["finished"], timezone.utc) if t.get("finished") else None
            if status == "processing" or (finished and finished >= _aware(since)):
                step = t.get("step") or ""
                if step.startswith("Validating"):
                    status = "validating"
                done, total = t.get("done") or 0, t.get("total") or 0
                out.append(_entry(
                    id=f"piper:{t.get('started')}", source="piper", operation=f"Piper {t.get('kind', 'task')}"
                    + (f": {t['target']}" if t.get("target") else ""), module="Settings (speech engines)",
                    status=status, stage=step if status not in ("completed",) else "Completed",
                    percent=(100.0 if status == "completed" else round(100 * done / total, 1) if total else None),
                    done=done or None, total=total or None, unit="bytes" if total else "", started_at=started,
                    updated_at=started, finished_at=finished, eta_s=_rate_eta(done, total, started) if total else None,
                    error=t.get("error") or None, target={"page": "settings", "project_id": None}))
    except Exception:  # noqa: BLE001 - a missing engine simply has no task
        pass
    try:
        from app.ai import comfyui_runtime
        st = comfyui_runtime.status(check=False)
        if st.get("state") == comfyui_runtime.STARTING:
            started = datetime.fromisoformat(st["started_at"]).astimezone(timezone.utc) if st.get("started_at") else None
            out.append(_entry(id=f"comfyui:{st.get('started_at')}", source="comfyui", operation="Starting ComfyUI",
                              module="Image engine", status="starting", stage=st.get("detail") or "Starting",
                              started_at=started, updated_at=started, target={"page": "settings", "project_id": None}))
    except Exception:  # noqa: BLE001
        pass
    try:
        from app.images import model_registry
        for m in model_registry.models():
            if m.get("status") == model_registry.VALIDATING:
                out.append(_entry(id=f"model:{m['key']}", source="model", operation=f"Validating {m['display_name']}",
                                  module="Image models", status="validating",
                                  stage="Test generation on the GPU (no measurable progress)",
                                  target={"page": "settings", "project_id": None}))
    except Exception:  # noqa: BLE001
        pass
    return out


def jobs(db: Session, recent_minutes: int = RECENT_MINUTES) -> dict:
    now = utc_now()
    since = now - timedelta(minutes=max(1, min(recent_minutes, 24 * 60)))
    projects = {p.id: p for p in db.scalars(select(Project))}
    items = _ai_jobs(db, projects, since) + _renders(db, projects, since) + _voice(db, projects, since) \
        + _designs(db, since) + _system(since)
    order = {"processing": 0, "validating": 0, "finalising": 0, "preparing": 0, "starting": 0, "queued": 1}
    items.sort(key=lambda e: (not e["active"], order.get(e["status"], 2), -(datetime.fromisoformat(
        e["updated_at"] or e["started_at"] or "1970-01-01T00:00:00+00:00").timestamp())))
    return {"items": items, "active": sum(1 for e in items if e["active"]), "server_time": _iso(now)}


def cancel(db: Session, job_id: str) -> dict:
    """Send cancellation to the real operation; returns its new state. Only kinds with a real cancel are accepted."""
    from app.storage.safety import StorageError

    source, _, ref = job_id.partition(":")
    if source == "render":
        from app.editing import render
        job = db.get(RenderJob, ref)
        if job is None:
            raise StorageError("Job not found.", 404)
        try:
            render.cancel(db, db.get(Project, job.project_id), ref)
        except Exception as exc:  # TimelineError etc.
            raise StorageError(getattr(exc, "message", None) or str(exc), 409) from exc
    elif source == "voice":
        from app.voice import generation
        a = db.get(VoiceStudioAsset, int(ref))
        if a is None:
            raise StorageError("Job not found.", 404)
        try:
            generation.cancel(db, a)
        except Exception as exc:  # noqa: BLE001
            raise StorageError(getattr(exc, "message", None) or str(exc), 409) from exc
    else:
        raise StorageError("This operation cannot be cancelled safely.", 409)
    entry = next((e for e in jobs(db)["items"] if e["id"] == job_id), None)
    return {"job": entry}
