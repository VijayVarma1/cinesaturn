from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.ai.jobs import JobRequestError, serialize_job
from app.core.database import get_db
from app.director import service
from app.director.service import DirectorError
from app.models import Project

router = APIRouter(prefix="/api/projects/{project_id}/director", tags=["AI Director"])


class ConceptRequest(BaseModel):
    count: int = Field(default=3, ge=2, le=5)
    direction: str = Field(default="", max_length=2000)


class SelectRequest(BaseModel):
    concept_id: str = Field(max_length=16)


class PlanRequest(BaseModel):
    direction: str = Field(default="", max_length=2000)


class ApproveRequest(BaseModel):
    acknowledge_warnings: bool = False


def _project(db: Session, project_id: int) -> Project:
    project = db.get(Project, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    return project


def _writable(db: Session, project_id: int) -> Project:
    project = _project(db, project_id)
    if project.archived_at is not None:
        raise HTTPException(status_code=409, detail="Archived projects are read-only")
    return project


def _call(fn, *args):
    try:
        return fn(*args)
    except DirectorError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
    except JobRequestError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("")
def get_director(project_id: int, db: Session = Depends(get_db)):
    return _call(service.director_state, db, _project(db, project_id))


@router.post("/concepts", status_code=202)
def generate_concepts(project_id: int, body: ConceptRequest, background: BackgroundTasks, db: Session = Depends(get_db)):
    job = _call(service.start_concepts, db, _writable(db, project_id), body.count, body.direction)
    background.add_task(service.run_director_job, job.id)
    return serialize_job(job)


@router.post("/concepts/{output_id}/select")
def select_concept(project_id: int, output_id: int, body: SelectRequest, db: Session = Depends(get_db)):
    project = _writable(db, project_id)
    _call(service.select_concept, db, project, output_id, body.concept_id)
    return service.director_state(db, project)


@router.post("/plan", status_code=202)
def generate_plan(project_id: int, body: PlanRequest, background: BackgroundTasks, db: Session = Depends(get_db)):
    job = _call(service.start_plan, db, _writable(db, project_id), body.direction)
    background.add_task(service.run_director_job, job.id)
    return serialize_job(job)


@router.post("/plan/{output_id}/approve")
def approve_plan(
    project_id: int, output_id: int, body: ApproveRequest | None = None, db: Session = Depends(get_db)
):
    project = _writable(db, project_id)
    _call(service.approve_plan, db, project, output_id, bool(body and body.acknowledge_warnings))
    return service.director_state(db, project)
