"""
Project routes added in Sprint 1. The original create/list/get/delete
routes remain in main.py unchanged in path and behaviour.
"""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models import Project
from app.models.project import utc_now
from app.schemas.project import ProjectResponse, ProjectUpdate
from app.services.project_service import serialize_project

router = APIRouter(prefix="/api/projects", tags=["Projects"])


def _get_project_or_404(db: Session, project_id: int) -> Project:
    project = db.get(Project, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    return project


@router.patch("/{project_id}", response_model=ProjectResponse)
def update_project(project_id: int, data: ProjectUpdate, db: Session = Depends(get_db)):
    project = _get_project_or_404(db, project_id)

    changes = data.model_dump(exclude_unset=True, exclude_none=True)
    if not changes:
        raise HTTPException(status_code=422, detail="No fields to update")

    for field, value in changes.items():
        setattr(project, field, value.strip() if isinstance(value, str) and field != "description" else value)

    project.updated_at = utc_now()
    db.commit()
    db.refresh(project)
    return serialize_project(db, project)


@router.post("/{project_id}/archive", response_model=ProjectResponse)
def archive_project(project_id: int, db: Session = Depends(get_db)):
    project = _get_project_or_404(db, project_id)
    if project.archived_at is None:
        project.archived_at = utc_now()
        project.updated_at = project.archived_at
        db.commit()
        db.refresh(project)
    return serialize_project(db, project)


@router.post("/{project_id}/unarchive", response_model=ProjectResponse)
def unarchive_project(project_id: int, db: Session = Depends(get_db)):
    project = _get_project_or_404(db, project_id)
    if project.archived_at is not None:
        project.archived_at = None
        project.updated_at = utc_now()
        db.commit()
        db.refresh(project)
    return serialize_project(db, project)
