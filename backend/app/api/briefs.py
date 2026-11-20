from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.creative_briefs.service import (
    BriefLockedError,
    BriefValidationError,
    latest_brief,
    list_versions,
    save_brief,
    serialize_brief,
)
from app.models import Project
from app.workflows.registry import get_workflow

router = APIRouter(prefix="/api/projects/{project_id}/brief", tags=["Creative Briefs"])


class BriefSaveRequest(BaseModel):
    data: dict = Field(default_factory=dict)
    notes: str = Field(default="", max_length=2000)


def _project_and_workflow(db: Session, project_id: int):
    project = db.get(Project, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    workflow = get_workflow(project.workflow_id)
    if workflow is None:
        raise HTTPException(status_code=409, detail=f"Unknown workflow '{project.workflow_id}'")
    return project, workflow


@router.get("")
def get_brief(project_id: int, db: Session = Depends(get_db)):
    project, workflow = _project_and_workflow(db, project_id)
    return serialize_brief(latest_brief(db, project.id), workflow)


@router.put("")
def put_brief(project_id: int, body: BriefSaveRequest, db: Session = Depends(get_db)):
    project, workflow = _project_and_workflow(db, project_id)
    if project.archived_at is not None:
        raise HTTPException(status_code=409, detail="Archived projects are read-only")
    try:
        brief = save_brief(db, project, workflow, body.data, body.notes, source="user")
    except BriefValidationError as exc:
        raise HTTPException(status_code=422, detail={"message": "Invalid brief", "errors": exc.errors}) from exc
    except BriefLockedError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return serialize_brief(brief, workflow)


@router.get("/versions")
def get_brief_versions(project_id: int, db: Session = Depends(get_db)):
    project, workflow = _project_and_workflow(db, project_id)
    return [
        {
            "version": b.version,
            "source": b.source,
            "notes": b.notes,
            "created_at": b.created_at,
            "approved_at": b.approved_at,
            "data": b.data,
        }
        for b in list_versions(db, project.id)
    ]
