from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models import Project
from app.schemas.workflow import (
    ProjectStagesResponse,
    StageResponse,
    StageTransitionRequest,
    WorkflowSummary,
)
from app.workflows.registry import WorkflowDefinition, get_workflow, list_workflows
from app.workflows.service import (
    StageTransitionError,
    WorkflowNotFoundError,
    current_stage,
    describe_stage,
    ensure_project_stages,
    progress_percent,
    transition_stage,
)
from app.workflows.stages import STAGE_CATALOGUE

router = APIRouter(tags=["Workflows"])


def _summary(workflow: WorkflowDefinition) -> dict:
    return {
        **workflow.model_dump(include={
            "id", "name", "category", "domain", "status", "version",
            "description", "icon", "default_genre", "required_inputs",
        }),
        "stage_count": len(workflow.stages),
    }


@router.get("/api/workflows", response_model=list[WorkflowSummary])
def get_workflows(include_planned: bool = True):
    return [_summary(w) for w in list_workflows(include_planned=include_planned)]


@router.get("/api/workflows/{workflow_id}")
def get_workflow_detail(workflow_id: str):
    workflow = get_workflow(workflow_id)
    if workflow is None:
        raise HTTPException(status_code=404, detail="Workflow not found")

    data = workflow.model_dump()
    data["stages"] = [
        {
            "key": ref.key,
            "label": STAGE_CATALOGUE[ref.key].label,
            "description": STAGE_CATALOGUE[ref.key].description,
            "engine": STAGE_CATALOGUE[ref.key].engine,
            "domain": STAGE_CATALOGUE[ref.key].domain,
            "requires_approval": ref.requires_approval,
            "exit_conditions": ref.exit_conditions,
            "sequence": index,
        }
        for index, ref in enumerate(workflow.stages, start=1)
    ]
    return data


def _project_or_404(db: Session, project_id: int) -> Project:
    project = db.get(Project, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    return project


def _stages_payload(db: Session, project: Project) -> dict:
    try:
        stages = ensure_project_stages(db, project)
    except WorkflowNotFoundError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc

    stages = sorted(stages, key=lambda s: s.sequence)
    active = current_stage(stages)
    return {
        "project_id": project.id,
        "workflow_id": project.workflow_id,
        "workflow_name": get_workflow(project.workflow_id).name,
        "progress": progress_percent(stages),
        "current_stage": active.stage_key if active else None,
        "stages": [describe_stage(stage, db) for stage in stages],
    }


@router.get("/api/projects/{project_id}/stages", response_model=ProjectStagesResponse)
def get_project_stages(project_id: int, db: Session = Depends(get_db)):
    return _stages_payload(db, _project_or_404(db, project_id))


@router.patch(
    "/api/projects/{project_id}/stages/{stage_key}",
    response_model=StageResponse,
)
def update_project_stage(
    project_id: int,
    stage_key: str,
    data: StageTransitionRequest,
    db: Session = Depends(get_db),
):
    project = _project_or_404(db, project_id)

    if project.archived_at is not None:
        raise HTTPException(status_code=409, detail="Archived projects are read-only")

    try:
        stage = transition_stage(db, project, stage_key, data.status, data.notes)
    except KeyError:
        raise HTTPException(status_code=404, detail=f"Stage '{stage_key}' is not part of this workflow")
    except WorkflowNotFoundError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except StageTransitionError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc

    return describe_stage(stage, db)
