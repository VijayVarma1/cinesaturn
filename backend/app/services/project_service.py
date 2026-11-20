from sqlalchemy.orm import Session

from app.models import Project
from app.workflows.registry import get_workflow
from app.workflows.service import current_stage, ensure_project_stages, progress_percent


def serialize_project(db: Session, project: Project) -> dict:
    """Project + workflow summary in the shape of ProjectResponse."""
    workflow = get_workflow(project.workflow_id)

    if workflow is None:
        # A project whose workflow definition was removed stays readable.
        stages = list(project.stages)
        workflow_name = project.workflow_id
    else:
        stages = ensure_project_stages(db, project)
        workflow_name = workflow.name

    active = current_stage(stages)
    return {
        "id": project.id,
        "title": project.title,
        "genre": project.genre,
        "description": project.description,
        "status": project.status,
        "created_at": project.created_at,
        "workflow_id": project.workflow_id,
        "workflow_name": workflow_name,
        "updated_at": project.updated_at,
        "archived_at": project.archived_at,
        "progress": progress_percent(stages),
        "current_stage": active.stage_key if active else None,
    }
