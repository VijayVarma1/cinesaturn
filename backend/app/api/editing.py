from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.editing import ffmpeg, render
from app.editing import timeline as service
from app.editing.timeline import TimelineError
from app.models import Project

router = APIRouter(tags=["Editing & rendering"])


class GenerateTimeline(BaseModel):
    format: str | None = Field(default=None, pattern=r"^(16:9|9:16|1:1)$")   # default: brief aspect / workflow
    fps: int = 24


class EditTimeline(BaseModel):
    content: dict
    note: str = Field(default="", max_length=1000)


class Approve(BaseModel):
    acknowledge_warnings: bool = False
    contact_sheet_reviewed: bool = False          # Phase 11.8: final films only
    note: str = Field(default="", max_length=1000)


class FullReview(BaseModel):
    confirmed: bool = False
    watched_seconds: float = Field(default=0, ge=0)
    tracking: str = Field(default="player", pattern="^(player|unavailable)$")
    note: str = Field(default="", max_length=1000)


class ContactSheetReview(BaseModel):
    reviewed: bool = True
    note: str = Field(default="", max_length=1000)


class RenderRequest(BaseModel):
    kind: str = Field(default="preview", pattern="^(preview|final)$")
    scene: int | None = Field(default=None, ge=1)


def _project(db: Session, project_id: int, writable: bool = False) -> Project:
    project = db.get(Project, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    if writable and project.archived_at is not None:
        raise HTTPException(status_code=409, detail="Archived projects are read-only")
    return project


def _call(fn, *args, **kwargs):
    try:
        return fn(*args, **kwargs)
    except TimelineError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc


@router.get("/api/projects/{project_id}/timeline")
def get_state(project_id: int, db: Session = Depends(get_db)):
    project = _project(db, project_id)
    return {**service.state(db, project), "renders": render.jobs(db, project), "renderer": ffmpeg.discover()}


@router.post("/api/projects/{project_id}/timeline/generate", status_code=201)
def generate(project_id: int, body: GenerateTimeline, db: Session = Depends(get_db)):
    project = _project(db, project_id, writable=True)
    tl = _call(service.generate, db, project, body.format, body.fps)
    return service.serialize(db, project, tl)


@router.get("/api/projects/{project_id}/timeline/{timeline_id}")
def get_timeline(project_id: int, timeline_id: int, db: Session = Depends(get_db)):
    project = _project(db, project_id)
    return service.serialize(db, project, _call(service._timeline, db, project, timeline_id))


@router.put("/api/projects/{project_id}/timeline/{timeline_id}")
def edit(project_id: int, timeline_id: int, body: EditTimeline, db: Session = Depends(get_db)):
    project = _project(db, project_id, writable=True)
    tl = _call(service.edit, db, project, timeline_id, body.content, body.note)
    return service.serialize(db, project, tl)


@router.post("/api/projects/{project_id}/timeline/{timeline_id}/refresh-media")
def refresh_media(project_id: int, timeline_id: int, db: Session = Depends(get_db)):
    project = _project(db, project_id, writable=True)
    return service.serialize(db, project, _call(service.refresh_media, db, project, timeline_id))


@router.post("/api/projects/{project_id}/timeline/{timeline_id}/approve")
def approve(project_id: int, timeline_id: int, body: Approve, db: Session = Depends(get_db)):
    project = _project(db, project_id, writable=True)
    tl = _call(service.approve, db, project, timeline_id, body.acknowledge_warnings)
    return service.serialize(db, project, tl)


@router.post("/api/projects/{project_id}/timeline/{timeline_id}/render", status_code=202)
def start_render(project_id: int, timeline_id: int, body: RenderRequest, background: BackgroundTasks,
                 db: Session = Depends(get_db)):
    project = _project(db, project_id, writable=True)
    job = _call(render.start_render, db, project, timeline_id, body.kind, body.scene)
    background.add_task(render.run_render, job.id)
    return render.serialize(job)


@router.post("/api/projects/{project_id}/renders/{job_id}/cancel")
def cancel_render(project_id: int, job_id: str, db: Session = Depends(get_db)):
    project = _project(db, project_id)
    return render.serialize(_call(render.cancel, db, project, job_id))


@router.get("/api/renders/{job_id}/file")
def render_file(job_id: str, db: Session = Depends(get_db)):
    return FileResponse(_call(render.render_file, db, job_id), media_type="video/mp4")


@router.get("/api/render/health")
def renderer_health(refresh: bool = False):
    if refresh:
        ffmpeg.discover.cache_clear()
    return ffmpeg.discover()


class FFmpegPathRequest(BaseModel):
    path: str | None = Field(default=None, max_length=1000)


@router.put("/api/render/ffmpeg-path")
def set_ffmpeg_path(body: FFmpegPathRequest):
    try:
        return ffmpeg.set_configured_path(body.path)
    except ffmpeg.FFmpegPathError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


class FinalRequest(BaseModel):
    profile: str | None = Field(default=None, pattern="^(1080p|2160p|vertical_1080|square_1080)$")   # None: workflow default
    codec: str | None = Field(default=None, pattern="^(h264|h265)$")
    subtitles: str | None = Field(default=None, pattern="^(none|soft|burned)$")
    intro_text: str = Field(default="", max_length=200)
    outro_text: str = Field(default="", max_length=200)
    intro_seconds: float = Field(default=4.0, ge=1, le=15)
    outro_seconds: float = Field(default=4.0, ge=1, le=15)


@router.post("/api/projects/{project_id}/timeline/{timeline_id}/final", status_code=202)
def start_final(project_id: int, timeline_id: int, body: FinalRequest, background: BackgroundTasks,
                db: Session = Depends(get_db)):
    from app.editing import final

    project = _project(db, project_id, writable=True)
    job = _call(final.start_final, db, project, timeline_id, body.model_dump())
    background.add_task(final.run_final, job.id)
    return render.serialize(job)


@router.post("/api/projects/{project_id}/renders/{job_id}/retry", status_code=202)
def retry_final(project_id: int, job_id: str, background: BackgroundTasks, db: Session = Depends(get_db)):
    from app.editing import final

    project = _project(db, project_id, writable=True)
    job = _call(final.retry, db, project, job_id)
    background.add_task(final.run_final, job.id)
    return render.serialize(job)


@router.post("/api/projects/{project_id}/renders/{job_id}/approve")
def approve_film(project_id: int, job_id: str, body: Approve, db: Session = Depends(get_db)):
    from app.editing import final

    project = _project(db, project_id, writable=True)
    return render.serialize(_call(final.approve_film, db, project, job_id, body.acknowledge_warnings,
                                  body.contact_sheet_reviewed, body.note), db)


@router.post("/api/projects/{project_id}/renders/{job_id}/full-review")
def full_review(project_id: int, job_id: str, body: FullReview, db: Session = Depends(get_db)):
    """Full-film review: the person watched the complete film in the player. Does not approve it."""
    from app.editing import final

    project = _project(db, project_id, writable=True)
    return render.serialize(_call(final.record_full_review, db, project, job_id, body.confirmed, body.watched_seconds,
                                  body.tracking, body.note), db)


@router.post("/api/projects/{project_id}/renders/{job_id}/contact-sheet-review")
def contact_sheet_review(project_id: int, job_id: str, body: ContactSheetReview, db: Session = Depends(get_db)):
    from app.editing import final

    project = _project(db, project_id, writable=True)
    return render.serialize(_call(final.record_contact_sheet_review, db, project, job_id, body.reviewed, body.note), db)


@router.post("/api/projects/{project_id}/renders/{job_id}/film-review", status_code=202)
def rerun_film_review(project_id: int, job_id: str, background: BackgroundTasks, db: Session = Depends(get_db)):
    """Run the spoken-line film review again after it was interrupted or failed."""
    from app.editing import final
    from app.video.review import film_review

    project = _project(db, project_id, writable=True)
    job = _call(final.restart_film_review, db, project, job_id)
    background.add_task(film_review, job.id)
    return render.serialize(job, db)


@router.get("/api/projects/{project_id}/renders/{job_id}/contact-sheet")
def contact_sheet(project_id: int, job_id: str, db: Session = Depends(get_db)):
    """Phase 11.8: one frame per second of a final render, with the moments worth a look marked."""
    from app.editing import contact_sheet as sheet

    return _call(sheet.build, db, _project(db, project_id), job_id)


@router.get("/api/renders/{job_id}/contact/{index}.jpg")
def contact_frame(job_id: str, index: int, db: Session = Depends(get_db)):
    from app.editing import contact_sheet as sheet

    return FileResponse(_call(sheet.frame_file, db, job_id, index), media_type="image/jpeg")


@router.get("/api/renders/{job_id}/qa.md")
def qa_report(job_id: str, db: Session = Depends(get_db)):
    from fastapi.responses import PlainTextResponse

    from app.editing import final
    from app.models.editing import RenderJob

    job = db.get(RenderJob, job_id)
    if job is None or job.kind != "final" or not job.output.get("qa"):
        raise HTTPException(status_code=404, detail="No QA report for this render.")
    return PlainTextResponse(final.qa_report_markdown(job), media_type="text/markdown",
                             headers={"Content-Disposition": f'attachment; filename="qa_{job_id[:8]}.md"'})


@router.get("/api/render/profiles")
def render_profiles():
    from app.editing import final

    return {"profiles": {k: {"format": f, "width": w, "height": h} for k, (f, w, h) in final.PROFILES.items()},
            "codecs": list(final.CODECS), "font": final.font_path()}
