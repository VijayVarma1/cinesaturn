"""
Workflow execution state: creating project stages and moving them
through the stage status model.

Transition rules
----------------
not_started    -> in_progress            (all earlier stages must be done)
needs_revision -> in_progress
in_progress    -> in_review              (approval stages)
in_progress    -> completed              (non-approval stages)
in_review      -> approved | in_progress (approve / request changes)
approved|completed -> in_progress        (reopen; later stages that had
                                          started become needs_revision)
"""

from sqlalchemy.orm import Session

from app.models import Project, ProjectStage
from app.models.project import utc_now
from app.workflows.conditions import condition_status, failing_conditions
from app.workflows.registry import WorkflowDefinition, WorkflowStageRef, get_workflow
from app.workflows.stages import (
    APPROVED,
    COMPLETED,
    DONE_STATUSES,
    IN_PROGRESS,
    IN_REVIEW,
    NEEDS_REVISION,
    NOT_STARTED,
    SKIPPED,
    STAGE_CATALOGUE,
)


class StageTransitionError(Exception):
    pass


class WorkflowNotFoundError(Exception):
    pass


def require_workflow(workflow_id: str) -> WorkflowDefinition:
    workflow = get_workflow(workflow_id)
    if workflow is None:
        raise WorkflowNotFoundError(f"Unknown workflow '{workflow_id}'")
    return workflow


def ensure_project_stages(db: Session, project: Project) -> list[ProjectStage]:
    """
    Create any stages the project's workflow defines but the project
    does not have yet (new projects, and projects created before
    Sprint 1). Existing stage records are never removed or reset.
    """
    workflow = require_workflow(project.workflow_id)
    existing = {stage.stage_key: stage for stage in project.stages}
    changed = False

    for sequence, ref in enumerate(workflow.stages, start=1):
        stage = existing.get(ref.key)
        if stage is None:
            project.stages.append(
                ProjectStage(
                    stage_key=ref.key,
                    sequence=sequence,
                    status=NOT_STARTED,
                    requires_approval=ref.requires_approval,
                    notes="",
                )
            )
            changed = True
        elif stage.sequence != sequence or stage.requires_approval != ref.requires_approval:
            stage.sequence = sequence
            stage.requires_approval = ref.requires_approval
            changed = True

    if changed:
        db.commit()
        db.refresh(project)

    defined = {ref.key for ref in workflow.stages}
    return [stage for stage in project.stages if stage.stage_key in defined]


def progress_percent(stages: list[ProjectStage]) -> int:
    if not stages:
        return 0
    done = sum(1 for stage in stages if stage.status in DONE_STATUSES)
    return round(100 * done / len(stages))


PROJECT_COMPLETED = "Completed"
PROJECT_IN_PRODUCTION = "In production"


def refresh_project_status(project: Project, stages: list[ProjectStage]) -> None:
    """The project's status label follows its pipeline: "Completed" when every stage is done, back to
    "In production" if a stage of a completed project is reopened. Other labels are left as they are."""
    if not stages:
        return
    if progress_percent(stages) == 100:
        project.status = PROJECT_COMPLETED
    elif project.status == PROJECT_COMPLETED:
        project.status = PROJECT_IN_PRODUCTION


def refresh_all_project_statuses(db: Session) -> None:
    """Start-up pass (projects completed before the status followed the pipeline)."""
    from sqlalchemy import select
    for project in db.scalars(select(Project)):
        refresh_project_status(project, list(project.stages))
    db.commit()


def current_stage(stages: list[ProjectStage]) -> ProjectStage | None:
    for stage in sorted(stages, key=lambda s: s.sequence):
        if stage.status not in DONE_STATUSES:
            return stage
    return None


def transition_stage(
    db: Session,
    project: Project,
    stage_key: str,
    new_status: str,
    notes: str | None = None,
) -> ProjectStage:
    stages = sorted(ensure_project_stages(db, project), key=lambda s: s.sequence)
    stage = next((s for s in stages if s.stage_key == stage_key), None)
    if stage is None:
        raise KeyError(stage_key)

    old = stage.status
    now = utc_now()
    workflow = require_workflow(project.workflow_id)
    ref = stage_ref(workflow, stage_key)

    def fail(reason: str):
        raise StageTransitionError(
            f"Cannot move '{stage_key}' from {old} to {new_status}: {reason}"
        )

    if new_status == IN_PROGRESS:
        if old in (NOT_STARTED, NEEDS_REVISION):
            blocking = [
                s.stage_key for s in stages
                if s.sequence < stage.sequence and s.status not in DONE_STATUSES
            ]
            if blocking:
                fail(f"earlier stages are not finished ({', '.join(blocking)})")
            stage.started_at = stage.started_at or now
        elif old == IN_REVIEW:
            pass  # changes requested
        elif old in DONE_STATUSES:
            # Reopen for revision; later work is no longer trustworthy.
            for later in stages:
                if later.sequence > stage.sequence and later.status != NOT_STARTED:
                    later.status = NEEDS_REVISION
            stage.completed_at = None
            stage.approved_at = None
        else:
            fail("stage is already in progress")

    elif new_status == IN_REVIEW:
        if old != IN_PROGRESS:
            fail("only a stage in progress can be submitted for review")
        if not stage.requires_approval:
            fail("this stage does not require approval; mark it completed")
        _require_exit_conditions(db, project, ref, fail)

    elif new_status == APPROVED:
        if old != IN_REVIEW:
            fail("only a stage in review can be approved")
        _require_exit_conditions(db, project, ref, fail)
        stage.approved_at = now
        stage.completed_at = now
        _on_stage_approved(db, project, stage_key)

    elif new_status == SKIPPED:
        if ref is None or not ref.optional:
            fail("only stages this workflow marks as optional can be skipped")
        if old not in (NOT_STARTED, NEEDS_REVISION, IN_PROGRESS):
            fail("only a stage that is not finished can be skipped")
        blocking = [s.stage_key for s in stages if s.sequence < stage.sequence and s.status not in DONE_STATUSES]
        if blocking:
            fail(f"earlier stages are not finished ({', '.join(blocking)})")
        stage.completed_at = now

    elif new_status == COMPLETED:
        if old != IN_PROGRESS:
            fail("only a stage in progress can be completed")
        if stage.requires_approval:
            fail("this stage requires review and approval")
        _require_exit_conditions(db, project, ref, fail)
        stage.completed_at = now

    else:
        fail("status cannot be set directly")

    stage.status = new_status
    if notes is not None:
        stage.notes = notes.strip()
    project.updated_at = now
    db.flush()
    refresh_project_status(project, list(project.stages))

    db.commit()
    db.refresh(stage)
    return stage


def stage_ref(workflow: WorkflowDefinition, stage_key: str) -> WorkflowStageRef | None:
    return next((ref for ref in workflow.stages if ref.key == stage_key), None)


def _require_exit_conditions(db: Session, project: Project, ref: WorkflowStageRef | None, fail) -> None:
    if ref is None or not ref.exit_conditions:
        return
    reasons = failing_conditions(db, project, ref.exit_conditions)
    if reasons:
        fail("; ".join(reasons))


def _on_stage_approved(db: Session, project: Project, stage_key: str) -> None:
    if stage_key == "creative_brief":
        from app.creative_briefs.service import mark_latest_approved

        mark_latest_approved(db, project.id)


def describe_stage(stage: ProjectStage, db: Session | None = None) -> dict:
    stage_type = STAGE_CATALOGUE[stage.stage_key]
    conditions: list[dict] = []
    ref = None
    if db is not None:
        workflow = get_workflow(stage.project.workflow_id)
        ref = stage_ref(workflow, stage.stage_key) if workflow else None
        if ref and ref.exit_conditions:
            conditions = condition_status(db, stage.project, ref.exit_conditions)
    return {
        "exit_conditions": conditions,
        "manual": db is not None and not conditions,
        "key": stage.stage_key,
        "label": stage_type.label,
        "description": stage_type.description,
        "engine": stage_type.engine,
        "domain": stage_type.domain,
        "sequence": stage.sequence,
        "status": stage.status,
        "requires_approval": stage.requires_approval,
        "optional": bool(db is not None and ref is not None and ref.optional),
        "notes": stage.notes,
        "started_at": stage.started_at,
        "completed_at": stage.completed_at,
        "approved_at": stage.approved_at,
    }
