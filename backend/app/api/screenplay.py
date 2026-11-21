from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models import Project
from app.screenplay import service
from app.screenplay.service import ScreenplayError

router = APIRouter(prefix="/api/projects/{project_id}/screenplay", tags=["Screenplay"])


class ReviseRequest(BaseModel):
    notes: str = Field(min_length=1, max_length=2000)


class SceneEdit(BaseModel):
    heading: str
    elements: list[dict]


class ApproveRequest(BaseModel):
    acknowledge_warnings: bool = False


def _project(db: Session, project_id: int, writable: bool = False) -> Project:
    project = db.get(Project, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    if writable and project.archived_at is not None:
        raise HTTPException(status_code=409, detail="Archived projects are read-only")
    return project


def _call(fn, *args):
    try:
        return fn(*args)
    except ScreenplayError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc


@router.get("")
def get_state(project_id: int, db: Session = Depends(get_db)):
    return service.screenplay_state(db, _project(db, project_id))


@router.post("/generate", status_code=202)
def generate(project_id: int, background: BackgroundTasks, db: Session = Depends(get_db)):
    project = _project(db, project_id, writable=True)
    screenplay = _call(service.start_screenplay, db, project)
    background.add_task(service.run_screenplay_writing, screenplay.id)
    return service.screenplay_state(db, project)


@router.post("/{screenplay_id}/scenes/{number}/revise", status_code=202)
def revise(project_id: int, screenplay_id: int, number: int, body: ReviseRequest,
           background: BackgroundTasks, db: Session = Depends(get_db)):
    project = _project(db, project_id, writable=True)
    _call(service.request_revision, db, project, screenplay_id, number, body.notes)
    background.add_task(service.run_screenplay_writing, screenplay_id)
    return service.screenplay_state(db, project)


@router.put("/{screenplay_id}/scenes/{number}")
def edit(project_id: int, screenplay_id: int, number: int, body: SceneEdit, db: Session = Depends(get_db)):
    project = _project(db, project_id, writable=True)
    _call(service.edit_scene, db, project, screenplay_id, number, body.model_dump())
    return service.screenplay_state(db, project)


@router.post("/{screenplay_id}/regenerate-failed", status_code=202)
def regenerate_failed(project_id: int, screenplay_id: int, background: BackgroundTasks, db: Session = Depends(get_db)):
    project = _project(db, project_id, writable=True)
    _call(service.regenerate_failed, db, project, screenplay_id)
    background.add_task(service.run_screenplay_writing, screenplay_id)
    return service.screenplay_state(db, project)


@router.post("/{screenplay_id}/approve")
def approve(project_id: int, screenplay_id: int, body: ApproveRequest | None = None, db: Session = Depends(get_db)):
    project = _project(db, project_id, writable=True)
    _call(service.approve, db, project, screenplay_id, bool(body and body.acknowledge_warnings))
    return service.screenplay_state(db, project)


@router.get("/{screenplay_id}/export.fountain", response_class=PlainTextResponse)
def export(project_id: int, screenplay_id: int, db: Session = Depends(get_db)):
    text, filename = _call(service.export_fountain, db, _project(db, project_id), screenplay_id)
    return PlainTextResponse(
        text,
        media_type="text/plain; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
