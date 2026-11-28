"""Phase 11: animated video (movement and lip-sync clips) for a project's approved storyboard frames."""

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.ai import gpu
from app.core.database import get_db
from app.models import Project
from app.video import service
from app.video.service import VideoError

router = APIRouter(tags=["Animated video"])


class ClipsRequest(BaseModel):
    mode: str = Field(default="missing", pattern="^(missing|selected)$")
    shot_ids: list[str] | None = Field(default=None, max_length=100)
    prompts: dict[str, str] | None = None   # optional motion description per shot (edited by a person)


class LipSyncRequest(BaseModel):
    shot_id: str = Field(min_length=1, max_length=40)
    speech_asset_id: int | None = None      # default: every line mapped to the shot (Dialogue coverage)
    prompt: str = Field(default="", max_length=1500)


class DialogueChoice(BaseModel):
    mode: str = Field(pattern="^(lipsync|voice_over|auto)$")
    shot_id: str | None = Field(default=None, max_length=40)
    note: str = Field(default="", max_length=500)


def _project(db: Session, project_id: int, writable: bool = False) -> Project:
    project = db.get(Project, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    if writable and project.archived_at is not None:
        raise HTTPException(status_code=409, detail="Archived projects are read-only")
    return project


def _call(fn, *args, **kwargs):
    from app.video.dialogue import DialogueError

    try:
        return fn(*args, **kwargs)
    except DialogueError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
    except VideoError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
    except gpu.GpuUnavailable as exc:
        raise HTTPException(status_code=409, detail=exc.message) from exc


@router.get("/api/projects/{project_id}/video")
def get_state(project_id: int, db: Session = Depends(get_db)):
    return service.state(db, _project(db, project_id))


@router.post("/api/projects/{project_id}/video/generate", status_code=202)
def generate(project_id: int, body: ClipsRequest, background: BackgroundTasks, db: Session = Depends(get_db)):
    project = _project(db, project_id, True)
    ids = _call(service.start_clips, db, project, body.mode, body.shot_ids, body.prompts)
    background.add_task(service.run_video_batch, ids)
    return {"queued": len(ids), "job_ids": ids}


@router.post("/api/projects/{project_id}/video/lipsync", status_code=202)
def lipsync(project_id: int, body: LipSyncRequest, background: BackgroundTasks, db: Session = Depends(get_db)):
    project = _project(db, project_id, True)
    job_id = _call(service.start_lipsync, db, project, body.shot_id, body.speech_asset_id, body.prompt)
    background.add_task(service.run_video_batch, [job_id])
    return {"queued": 1, "job_ids": [job_id]}


# ---- Phase 11 rework: dialogue -> character -> shot, and lip sync for every spoken line

@router.get("/api/projects/{project_id}/video/dialogue")
def dialogue_coverage(project_id: int, db: Session = Depends(get_db)):
    from app.video import dialogue

    return _call(dialogue.coverage, db, _project(db, project_id))


@router.put("/api/projects/{project_id}/video/dialogue/{line_key}")
def choose_dialogue_shot(project_id: int, line_key: str, body: DialogueChoice, db: Session = Depends(get_db)):
    from app.video import dialogue

    project = _project(db, project_id, True)
    _call(dialogue.assign, db, project, line_key, body.mode, body.shot_id, body.note)
    return _call(dialogue.coverage, db, project)


@router.post("/api/projects/{project_id}/video/lipsync-all", status_code=202)
def lipsync_all(project_id: int, background: BackgroundTasks, db: Session = Depends(get_db)):
    project = _project(db, project_id, True)
    ids, skipped = _call(service.start_all_lipsync, db, project)
    background.add_task(service.run_video_batch, ids)
    return {"queued": len(ids), "job_ids": ids, "skipped": skipped}
