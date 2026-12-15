from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models import Project
from app.production import service
from app.production.service import ProductionError

router = APIRouter(tags=["Production management"])


class DuplicateRequest(BaseModel):
    title: str = Field(default="", max_length=200)


class BackupRequest(BaseModel):
    note: str = Field(default="", max_length=500)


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
    except ProductionError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc


@router.get("/api/projects/{project_id}/overview")
def overview(project_id: int, db: Session = Depends(get_db)):
    return service.overview(db, _project(db, project_id))


@router.post("/api/projects/{project_id}/stages/sync")
def sync_stages(project_id: int, db: Session = Depends(get_db)):
    project = _project(db, project_id, writable=True)
    return {"changes": service.sync_stages(db, project), "stages": service._stages(db, project)}


@router.post("/api/projects/{project_id}/duplicate", status_code=201)
def duplicate(project_id: int, body: DuplicateRequest, db: Session = Depends(get_db)):
    from app.services.project_service import serialize_project

    copy = service.duplicate(db, _project(db, project_id), body.title)
    return serialize_project(db, copy)


@router.get("/api/projects/{project_id}/export")
def export(project_id: int, media: bool = True, db: Session = Depends(get_db)):
    path = service.export_project(db, _project(db, project_id), include_media=media)
    return FileResponse(path, media_type="application/zip", filename=path.name)


class CleanupRequest(BaseModel):
    ids: list[str] = Field(min_length=1, max_length=2000)
    confirm: str = ""


@router.get("/api/system/cleanup")
def cleanup_report(db: Session = Depends(get_db)):
    from app.production import cleanup
    return cleanup.report(db)


@router.post("/api/system/cleanup")
def cleanup_move(body: CleanupRequest, db: Session = Depends(get_db)):
    from app.production import cleanup
    try:
        return cleanup.move_to_recycle(db, body.ids, body.confirm)
    except cleanup.CleanupError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc


@router.get("/api/system/diagnostics")
def diagnostics(db: Session = Depends(get_db)):
    from app.production import diagnostics as diag

    return diag.report(db)


@router.get("/api/system/summary")
def summary(db: Session = Depends(get_db)):
    """Real counts for the Dashboard (projects, scenes, images, clips, audio, AI jobs, final films, designs)."""
    return service.workspace_summary(db)


@router.get("/api/system/storage")
def storage(db: Session = Depends(get_db)):
    return service.studio_storage(db)


@router.get("/api/system/backups")
def backups():
    return service.list_backups()


@router.post("/api/system/backups", status_code=202)
def create_backup(body: BackupRequest, background: BackgroundTasks):
    if service._backup_lock.locked():
        raise HTTPException(status_code=409, detail="A backup is already running.")
    background.add_task(_safe_backup, body.note)
    return {"started": True}


def _safe_backup(note: str) -> None:
    try:
        service.create_backup(note)
    except ProductionError:
        pass


@router.post("/api/system/backups/{name}/verify")
def verify_backup(name: str):
    return _call(service.verify_backup, name)
