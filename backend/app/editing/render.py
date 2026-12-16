"""
Render jobs: asynchronous, one at a time (CPU encoding; never takes the GPU), with progress, cancellation,
output validation (ffprobe) and recovery after a restart.
"""

import hashlib
import subprocess
import threading
import uuid
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import DATA_DIR
from app.core.logging import logged_jobs
from app.core.database import SessionLocal
from app.editing import ffmpeg
from app.editing.timeline import FORMATS, TimelineError, _timeline, validate
from app.models import Project
from app.models.editing import RenderJob, Timeline
from app.models.gpu_asset import Asset
from app.models.project import utc_now

RENDER_ROOT = DATA_DIR / "renders"
RENDER_LOCK = threading.Lock()
PREVIEW_DIVISOR = 3  # 1920x1080 -> 640x360
ACTIVE = ("queued", "running")
_processes: dict[str, subprocess.Popen] = {}
_cancelled: set[str] = set()


def _even(n: float) -> int:
    v = int(round(n))
    return v if v % 2 == 0 else v - 1


def output_size(fmt: str, kind: str) -> tuple[int, int]:
    w, h = FORMATS[fmt]
    if kind == "preview":
        return _even(w / PREVIEW_DIVISOR), _even(h / PREVIEW_DIVISOR)
    return w, h


def start_render(db: Session, project: Project, timeline_id: int, kind: str = "preview",
                 scene: int | None = None) -> RenderJob:
    if kind != "preview":
        raise TimelineError("Final renders use POST /api/projects/{id}/timeline/{timeline_id}/final.", 422)
    tl = _timeline(db, project, timeline_id)
    check = validate(db, project, tl)
    if check["errors"]:
        raise TimelineError("Fix the timeline before rendering: " + " ".join(check["errors"][:3]))
    if scene is not None and not any(c["scene"] == scene for c in tl.content["clips"]):
        raise TimelineError(f"Scene {scene} has no clips in this timeline.", 422)
    tool = ffmpeg.discover()
    if not tool["available"]:
        raise TimelineError(tool["detail"])
    active = db.scalars(select(RenderJob).where(RenderJob.project_id == project.id,
                                                RenderJob.status.in_(ACTIVE))).first()
    if active:
        raise TimelineError("A render for this project is already queued or running.")
    w, h = output_size(tl.content["format"], kind)
    job = RenderJob(id=str(uuid.uuid4()), project_id=project.id, timeline_id=tl.id, kind=kind, scene=scene,
                    status="queued", settings={"width": w, "height": h, "fps": tl.content["fps"],
                                               "format": tl.content["format"], "framing": tl.content["framing"],
                                               "codec": "libx264", "quality": kind}, output={})
    db.add(job)
    db.commit()
    db.refresh(job)
    return job


def cancel(db: Session, project: Project, job_id: str) -> RenderJob:
    job = db.get(RenderJob, job_id)
    if job is None or job.project_id != project.id:
        raise TimelineError("Render job not found.", 404)
    if job.status not in ACTIVE:
        raise TimelineError(f"The render is already {job.status}.")
    _cancelled.add(job_id)
    proc = _processes.get(job_id)
    if proc and proc.poll() is None:
        proc.kill()
    job.status, job.error, job.finished_at = "cancelled", "Cancelled by the user.", utc_now()
    db.commit()
    db.refresh(job)
    return job


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


@logged_jobs("preview render", "render")
def run_render(job_id: str, session_factory=SessionLocal) -> None:
    with RENDER_LOCK:
        with session_factory() as db:
            job = db.get(RenderJob, job_id)
            if job is None or job.status != "queued" or job_id in _cancelled:
                return
            job.status, job.started_at = "running", utc_now()
            db.commit()
            try:
                _render(db, job)
            except (TimelineError, ffmpeg.FFmpegError, OSError) as exc:
                db.rollback()
                job = db.get(RenderJob, job_id)
                if job.status != "cancelled" and job_id not in _cancelled:
                    job.status = "failed"
                    job.error = getattr(exc, "message", None) or str(exc)
                job.finished_at = job.finished_at or utc_now()
                db.commit()
            finally:
                _processes.pop(job_id, None)


def set_stage(db: Session, job: RenderJob, stage: str) -> None:
    """Record the step a render has actually reached (read by the shared progress view; no new column)."""
    job.output = {**(job.output or {}), "stage": stage}
    db.commit()


def _render(db: Session, job: RenderJob) -> None:
    set_stage(db, job, "preparing")
    project = db.get(Project, job.project_id)
    tl = db.get(Timeline, job.timeline_id)
    clips = [c for c in tl.content["clips"] if job.scene is None or c["scene"] == job.scene]
    content = dict(tl.content)
    if job.scene is not None:  # scene previews: film fades only where the scene starts/ends the film
        content["fade_in"] = tl.content["fade_in"] and clips[0] is tl.content["clips"][0]
        content["fade_out"] = tl.content["fade_out"] and clips[-1] is tl.content["clips"][-1]
        clips = [dict(c) for c in clips]
        clips[-1]["transition"] = "cut"
    # integrity: the exact approved bytes the timeline references (animated clip or still), nothing else
    from app.editing.media import resolve

    set_stage(db, job, "resolving")
    sources, clips = resolve(db, clips)
    tool = ffmpeg.discover()
    if not tool["available"]:
        raise TimelineError(tool["detail"])
    folder = RENDER_ROOT / f"project_{project.id}"
    folder.mkdir(parents=True, exist_ok=True)
    scope = f"scene{job.scene:02d}" if job.scene is not None else "film"
    out = folder / f"timeline_v{tl.version:03d}_{scope}_{job.kind}_{job.id[:8]}.mp4"
    w, h = job.settings["width"], job.settings["height"]
    args, expected = ffmpeg.build_command(tool["path"], clips, sources, content, out, w, h, job.kind)
    graph_file = out.with_suffix(".filtergraph.txt")
    args = ffmpeg.externalize_graph(args, graph_file, tool.get("version"))

    def progress(value: float) -> None:
        if abs(value - job.progress) >= 0.02:
            job.progress = round(value, 3)
            db.commit()

    set_stage(db, job, "encoding")
    try:
        log = ffmpeg.run(args, expected, progress, register=lambda p: _processes.__setitem__(job.id, p))
    finally:
        graph_file.unlink(missing_ok=True)
    db.refresh(job)
    if job.id in _cancelled or job.status == "cancelled":
        out.unlink(missing_ok=True)
        return
    set_stage(db, job, "verifying")
    info = ffmpeg.probe(tool["ffprobe"], out)
    video = info["video"] or {}
    problems = []
    if (video.get("width"), video.get("height")) != (w, h):
        problems.append(f"size {video.get('width')}x{video.get('height')} instead of {w}x{h}")
    if abs(info["duration"] - expected) > max(0.25, 2 / tl.content["fps"]):
        problems.append(f"duration {info['duration']:.2f}s instead of {expected:.2f}s")
    if problems:
        raise TimelineError("Output validation failed: " + "; ".join(problems))
    job.relative_path = out.relative_to(DATA_DIR).as_posix()
    job.output = {**info, "expected_duration": expected, "sha256": _sha256(out), "clips": len(clips)}
    job.log = (log or "")[-4000:]
    job.status, job.progress, job.finished_at = "succeeded", 1.0, utc_now()
    db.commit()


def serialize(job: RenderJob, db: Session | None = None) -> dict:
    output = {k: v for k, v in (job.output or {}).items() if k != "timing"}
    view = {"id": job.id, "timeline_id": job.timeline_id, "kind": job.kind, "scene": job.scene,
            "status": job.status, "progress": job.progress, "settings": job.settings,
            "output": output, "approved_at": output.get("approved_at"),
            "error": job.error, "has_file": bool(job.relative_path), "created_at": job.created_at,
            "started_at": job.started_at, "finished_at": job.finished_at}
    if job.kind == "final":
        from app.video.review import effective_review
        if "review" in output:
            output["review"] = effective_review(job)
        if db is not None:
            from app.editing.final import approval_state, latest_final, render_versions
            from app.models import Project as _Project
            latest = latest_final(db, db.get(_Project, job.project_id))
            view["render_version"] = render_versions(db, job.project_id).get(job.id)
            view["is_latest_final"] = latest is not None and latest.id == job.id
            view["approval_state"] = approval_state(job, latest.id if latest else None)
    return view


def jobs(db: Session, project: Project, limit: int = 20) -> list[dict]:
    return [serialize(j, db) for j in db.scalars(select(RenderJob).where(RenderJob.project_id == project.id)
                                                 .order_by(RenderJob.created_at.desc()).limit(limit))]


def render_file(db: Session, job_id: str) -> Path:
    job = db.get(RenderJob, job_id)
    if job is None or not job.relative_path:
        raise TimelineError("Render output not found.", 404)
    path = (DATA_DIR / job.relative_path).resolve()
    if not str(path).startswith(str(DATA_DIR.resolve())) or not path.exists():
        raise TimelineError("Render file is missing.", 404)
    return path


def recover_interrupted(db: Session) -> None:
    for job in db.scalars(select(RenderJob).where(RenderJob.status.in_(ACTIVE))):
        job.status, job.error, job.finished_at = "failed", "Interrupted by a backend restart. Render again.", utc_now()
    # a film review that was "running" when the app stopped can never finish: record it as interrupted (re-runnable)
    from app.video.review import REVIEW_INTERRUPTED
    for job in db.scalars(select(RenderJob).where(RenderJob.kind == "final", RenderJob.status == "succeeded")):
        review = (job.output or {}).get("review")
        if review and review.get("status") == "running":
            job.output = {**job.output, "review": {**review, "status": "interrupted", "error": REVIEW_INTERRUPTED}}
    db.commit()


def mux_preview(db: Session, project: Project, mix, srt_text: str) -> RenderJob:
    """Combine the latest film preview of the mix's timeline with the rendered mix and soft subtitles."""
    if not mix.render.get("relative_path"):
        raise TimelineError("Render the audio mix first.")
    video = db.scalars(select(RenderJob).where(RenderJob.project_id == project.id,
                                               RenderJob.timeline_id == mix.timeline_id, RenderJob.kind == "preview",
                                               RenderJob.scene.is_(None), RenderJob.status == "succeeded")
                       .order_by(RenderJob.finished_at.desc())).first()
    if video is None:
        raise TimelineError("Render a whole-film preview of this timeline in Editing Studio first.")
    tool = ffmpeg.discover()
    if not tool["available"]:
        raise TimelineError(tool["detail"])
    folder = RENDER_ROOT / f"project_{project.id}"
    job = RenderJob(id=str(uuid.uuid4()), project_id=project.id, timeline_id=mix.timeline_id, kind="preview_av",
                    scene=None, status="running", started_at=utc_now(), output={},
                    settings={**video.settings, "audio_mix_id": mix.id, "audio_mix_version": mix.version,
                              "subtitles": "mov_text (soft)"})
    db.add(job)
    db.commit()
    out = folder / f"timeline_av_mix_v{mix.version:03d}_{job.id[:8]}.mp4"
    srt = out.with_suffix(".srt")
    srt.write_text(srt_text, encoding="utf-8")
    try:
        args = [tool["path"], "-hide_banner", "-y", "-nostdin", "-loglevel", "error",
                "-i", str(DATA_DIR / video.relative_path), "-i", str(DATA_DIR / mix.render["relative_path"]),
                "-i", str(srt), "-map", "0:v", "-map", "1:a", "-map", "2:s", "-c:v", "copy", "-c:a", "aac",
                "-b:a", "192k", "-c:s", "mov_text", "-metadata:s:s:0", "language=eng", "-shortest",
                "-movflags", "+faststart", str(out)]
        result = subprocess.run(args, capture_output=True, text=True, timeout=1800)
        if result.returncode != 0:
            raise TimelineError(f"Mux failed: {result.stderr.strip()[-600:]}")
        info = ffmpeg.probe(tool["ffprobe"], out)
        job.relative_path = out.relative_to(DATA_DIR).as_posix()
        job.output = {**info, "sha256": _sha256(out), "expected_duration": video.output.get("expected_duration")}
        job.status, job.progress, job.finished_at = "succeeded", 1.0, utc_now()
    except TimelineError as exc:
        job.status, job.error, job.finished_at = "failed", exc.message, utc_now()
        db.commit()
        raise
    finally:
        srt.unlink(missing_ok=True)
    db.commit()
    db.refresh(job)
    return job
