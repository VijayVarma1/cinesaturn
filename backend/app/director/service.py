"""
AI Director service (shared engine, workflow-independent).

Flow:  approved brief -> concept set (draft) -> person selects a concept
       -> production plan (draft) -> person approves the plan.

Workflow-specific behaviour comes from the workflow definition's
`director` block. Models come from the AI registry via tasks
(`creative_concept`, `production_plan`); nothing here names a model.
"""

from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.ai.jobs import create_text_job, run_job
from app.core.database import SessionLocal
from app.creative_briefs.service import BRIEF_STAGE_KEY, latest_brief
from app.director import prompts
from app.director.schemas import (
    MAX_CONCEPTS,
    MIN_CONCEPTS,
    ConceptSet,
    ProductionPlan,
    check_plan,
    plan_errors,
    concept_json_schema,
    parse_duration_seconds,
    plan_json_schema,
)
from app.models import DirectorOutput, GenerationJob, Project, ProjectBrief, ProjectStage
from app.models.ai_job import JOB_FAILED, JOB_QUEUED, JOB_RUNNING, JOB_SUCCEEDED
from app.models.director import APPROVED, DRAFT, OUTPUT_CONCEPTS, OUTPUT_PLAN, SUPERSEDED
from app.models.project import utc_now
from app.workflows.registry import WorkflowDefinition, get_workflow
from app.workflows.stages import APPROVED as STAGE_APPROVED
from app.workflows.stages import COMPLETED, IN_REVIEW, STAGE_CATALOGUE

DIRECTOR_TASKS = ("creative_concept", "production_plan")
LOCKED_STAGE_STATUSES = {IN_REVIEW, STAGE_APPROVED, COMPLETED}


class DirectorError(Exception):
    def __init__(self, message: str, status_code: int = 409):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


# ----------------------------------------------------------------- lookups

def _workflow(project: Project) -> WorkflowDefinition:
    workflow = get_workflow(project.workflow_id)
    if workflow is None:
        raise DirectorError(f"Unknown workflow '{project.workflow_id}'")
    return workflow


def _require_enabled(workflow: WorkflowDefinition):
    director = workflow.director
    if director is None or not director.enabled:
        reason = director.disabled_reason if director and director.disabled_reason else (
            f"The AI Director is not enabled for the {workflow.name} workflow."
        )
        raise DirectorError(reason)
    return director


def _stage(db: Session, project_id: int, key: str) -> ProjectStage | None:
    return db.scalars(
        select(ProjectStage).where(ProjectStage.project_id == project_id, ProjectStage.stage_key == key)
    ).first()


def approved_brief(db: Session, project: Project) -> ProjectBrief | None:
    """The brief counts only while its stage is approved and its latest version carries the approval."""
    stage = _stage(db, project.id, BRIEF_STAGE_KEY)
    brief = latest_brief(db, project.id)
    if stage is None or stage.status != STAGE_APPROVED or brief is None or brief.approved_at is None:
        return None
    return brief


def _require_brief(db: Session, project: Project) -> ProjectBrief:
    brief = approved_brief(db, project)
    if brief is None:
        raise DirectorError("Approve the creative brief first (Pipeline → Creative brief → Submit → Approve).")
    return brief


def _require_unlocked(db: Session, project: Project, workflow: WorkflowDefinition) -> None:
    stage_key = workflow.director.concept_stage
    stage = _stage(db, project.id, stage_key)
    if stage is not None and stage.status in LOCKED_STAGE_STATUSES:
        label = STAGE_CATALOGUE[stage_key].label
        raise DirectorError(f"The '{label}' stage is in review or approved. Reopen it to change the direction.")


def _active_job(db: Session, project_id: int) -> GenerationJob | None:
    return db.scalars(
        select(GenerationJob).where(
            GenerationJob.project_id == project_id,
            GenerationJob.task.in_(DIRECTOR_TASKS),
            GenerationJob.status.in_([JOB_QUEUED, JOB_RUNNING]),
        )
    ).first()


def _latest(db: Session, project_id: int, kind: str, status: str | None = None) -> DirectorOutput | None:
    query = select(DirectorOutput).where(DirectorOutput.project_id == project_id, DirectorOutput.kind == kind)
    if status:
        query = query.where(DirectorOutput.status == status)
    return db.scalars(query.order_by(DirectorOutput.version.desc()).limit(1)).first()


def selected_concept(db: Session, project: Project) -> tuple[DirectorOutput, dict] | None:
    """The approved concept set and the chosen concept, if it matches the current approved brief."""
    output = _latest(db, project.id, OUTPUT_CONCEPTS, APPROVED)
    brief = approved_brief(db, project)
    if output is None or brief is None or output.brief_version != brief.version:
        return None
    concept = next((c for c in output.content.get("concepts", []) if c["id"] == output.selected_concept_id), None)
    return (output, concept) if concept else None


def approved_plan(db: Session, project: Project) -> DirectorOutput | None:
    from app.workflows.registry import get_workflow

    workflow = get_workflow(project.workflow_id)
    if workflow is not None and workflow.director.plan_source:  # e.g. LFI: plan derived from an approved narrative
        from app.workflows.hooks import resolve

        return resolve(workflow.director.plan_source)(db, project)
    selection = selected_concept(db, project)
    plan = _latest(db, project.id, OUTPUT_PLAN, APPROVED)
    if selection is None or plan is None:
        return None
    concept_output, concept = selection
    if plan.based_on_output_id != concept_output.id or plan.content.get("concept", {}).get("id") != concept["id"]:
        return None
    if plan.brief_version != concept_output.brief_version:
        return None
    return plan


def _next_version(db: Session, project_id: int, kind: str) -> int:
    current = db.scalar(
        select(func.max(DirectorOutput.version)).where(
            DirectorOutput.project_id == project_id, DirectorOutput.kind == kind
        )
    )
    return (current or 0) + 1


# ----------------------------------------------------------------- actions

def start_concepts(db: Session, project: Project, count: int = 3, direction: str = "") -> GenerationJob:
    workflow = _workflow(project)
    _require_enabled(workflow)
    if not MIN_CONCEPTS <= count <= MAX_CONCEPTS:
        raise DirectorError(f"Request between {MIN_CONCEPTS} and {MAX_CONCEPTS} concepts.", 422)
    brief = _require_brief(db, project)
    _require_unlocked(db, project, workflow)
    if _active_job(db, project.id):
        raise DirectorError("The AI Director is already working on this project. Wait for it to finish.")

    return create_text_job(
        db,
        task="creative_concept",
        system=prompts.system_prompt(workflow),
        prompt=prompts.concepts_prompt(workflow, project.title, brief.data, count, direction),
        json_schema=concept_json_schema(count),
        project_id=project.id,
        metadata={
            "director": {
                "kind": OUTPUT_CONCEPTS,
                "brief_version": brief.version,
                "count": count,
                "direction": direction.strip()[:2000],
            }
        },
    )


def select_concept(db: Session, project: Project, output_id: int, concept_id: str) -> DirectorOutput:
    workflow = _workflow(project)
    _require_enabled(workflow)
    brief = _require_brief(db, project)
    _require_unlocked(db, project, workflow)

    output = db.get(DirectorOutput, output_id)
    if output is None or output.project_id != project.id or output.kind != OUTPUT_CONCEPTS:
        raise DirectorError("Concept set not found.", 404)
    if output.brief_version != brief.version:
        raise DirectorError("These concepts were generated from an older brief. Generate new concepts.")
    if output.status == SUPERSEDED:
        raise DirectorError("This concept set has been superseded. Use the latest concepts.")
    if not any(c["id"] == concept_id for c in output.content.get("concepts", [])):
        raise DirectorError(f"Concept '{concept_id}' is not in this set.", 404)

    changed = output.selected_concept_id != concept_id or output.status != APPROVED
    for other in db.scalars(
        select(DirectorOutput).where(
            DirectorOutput.project_id == project.id,
            DirectorOutput.kind == OUTPUT_CONCEPTS,
            DirectorOutput.status == APPROVED,
            DirectorOutput.id != output.id,
        )
    ):
        other.status = SUPERSEDED

    if changed:
        # A different creative direction invalidates any approved plan.
        for plan in db.scalars(
            select(DirectorOutput).where(
                DirectorOutput.project_id == project.id,
                DirectorOutput.kind == OUTPUT_PLAN,
                DirectorOutput.status == APPROVED,
            )
        ):
            plan.status = SUPERSEDED

    output.status = APPROVED
    output.selected_concept_id = concept_id
    output.approved_at = utc_now()
    project.updated_at = utc_now()
    db.commit()
    db.refresh(output)
    return output


def start_plan(db: Session, project: Project, direction: str = "") -> GenerationJob:
    workflow = _workflow(project)
    _require_enabled(workflow)
    brief = _require_brief(db, project)
    _require_unlocked(db, project, workflow)
    selection = selected_concept(db, project)
    if selection is None:
        raise DirectorError("Select a concept first.")
    if _active_job(db, project.id):
        raise DirectorError("The AI Director is already working on this project. Wait for it to finish.")

    concept_output, concept = selection
    stages = [(ref.key, STAGE_CATALOGUE[ref.key].label) for ref in workflow.stages]
    target = parse_duration_seconds(brief.data.get("duration"))

    return create_text_job(
        db,
        task="production_plan",
        system=prompts.system_prompt(workflow),
        prompt=prompts.plan_prompt(workflow, project.title, brief.data, concept, target, stages, direction),
        json_schema=plan_json_schema([key for key, _ in stages]),
        project_id=project.id,
        metadata={
            "director": {
                "kind": OUTPUT_PLAN,
                "brief_version": brief.version,
                "concept_output_id": concept_output.id,
                "concept_id": concept["id"],
                "target_seconds": target,
                "direction": direction.strip()[:2000],
            }
        },
    )


def approve_plan(
    db: Session, project: Project, output_id: int, acknowledge_warnings: bool = False
) -> DirectorOutput:
    workflow = _workflow(project)
    _require_enabled(workflow)
    _require_brief(db, project)
    _require_unlocked(db, project, workflow)

    plan = db.get(DirectorOutput, output_id)
    if plan is None or plan.project_id != project.id or plan.kind != OUTPUT_PLAN:
        raise DirectorError("Production plan not found.", 404)
    selection = selected_concept(db, project)
    if selection is None:
        raise DirectorError("Select a concept first.")
    concept_output, concept = selection
    if plan.based_on_output_id != concept_output.id or plan.content.get("concept", {}).get("id") != concept["id"]:
        raise DirectorError("This plan was made for a different concept. Generate a plan for the selected concept.")
    if plan.status == SUPERSEDED:
        raise DirectorError("This plan has been superseded.")

    validation = plan.content.get("validation", {})
    errors = validation.get("errors", [])
    warnings = validation.get("warnings", [])
    if errors:
        raise DirectorError("This plan has blocking problems and cannot be approved: " + " ".join(errors))
    if warnings and not acknowledge_warnings:
        raise DirectorError(
            f"This plan has {len(warnings)} warning(s). Review them and confirm you accept them to approve.",
            428,
        )

    for other in db.scalars(
        select(DirectorOutput).where(
            DirectorOutput.project_id == project.id,
            DirectorOutput.kind == OUTPUT_PLAN,
            DirectorOutput.status == APPROVED,
            DirectorOutput.id != plan.id,
        )
    ):
        other.status = SUPERSEDED
    plan.status = APPROVED
    plan.approved_at = utc_now()
    # Record exactly which warnings a person accepted (new dict so the JSON change is persisted).
    plan.content = {
        **plan.content,
        "approval": {
            "warnings_acknowledged": list(warnings),
            "acknowledged_at": plan.approved_at.isoformat() if warnings else None,
        },
    }
    project.updated_at = utc_now()
    db.commit()
    db.refresh(plan)
    return plan


# ----------------------------------------------------------------- job completion

def run_director_job(job_id: str, session_factory=SessionLocal) -> None:
    """Run the generation, then validate and store the result as a draft."""
    run_job(job_id, session_factory)

    with session_factory() as db:
        job = db.get(GenerationJob, job_id)
        if job is None or job.status != JOB_SUCCEEDED:
            return
        meta = (job.request.get("metadata") or {}).get("director") or {}
        project = db.get(Project, job.project_id) if job.project_id else None
        if project is None or not meta:
            return
        try:
            if meta["kind"] == OUTPUT_CONCEPTS:
                content = _concept_content(job.result_json)
                output = DirectorOutput(
                    project_id=project.id, kind=OUTPUT_CONCEPTS, brief_version=meta["brief_version"],
                    content=content,
                )
            else:
                workflow = _workflow(project)
                concept_output = db.get(DirectorOutput, meta["concept_output_id"])
                concept = next(
                    (c for c in (concept_output.content.get("concepts", []) if concept_output else [])
                     if c["id"] == meta["concept_id"]),
                    None,
                )
                if concept is None:
                    raise ValueError("the selected concept no longer exists")
                content = _plan_content(job.result_json, meta.get("target_seconds"), workflow, concept)
                output = DirectorOutput(
                    project_id=project.id, kind=OUTPUT_PLAN, brief_version=meta["brief_version"],
                    based_on_output_id=meta["concept_output_id"], content=content,
                )
        except (ValidationError, ValueError, TypeError, KeyError) as exc:
            job.status = JOB_FAILED
            job.error_code = "invalid_output"
            job.error_message = f"The model's output did not meet the director's requirements: {_short(exc)}"
            db.commit()
            return

        output.version = _next_version(db, project.id, output.kind)
        output.status = DRAFT
        output.job_id = job.id
        output.model_id = job.model_id
        output.direction = meta.get("direction", "")
        db.add(output)
        db.commit()


def _short(exc: Exception) -> str:
    if isinstance(exc, ValidationError):
        first = exc.errors()[0]
        location = ".".join(str(part) for part in first["loc"])
        return f"{location}: {first['msg']} ({exc.error_count()} problem(s))"
    return str(exc)[:300]


def _concept_content(data) -> dict:
    concept_set = ConceptSet.model_validate(data)
    return {
        "concepts": [
            {"id": f"C{index}", **concept.model_dump()}
            for index, concept in enumerate(concept_set.concepts, start=1)
        ]
    }


def _plan_content(data, target_seconds: int | None, workflow: WorkflowDefinition, concept: dict) -> dict:
    plan = ProductionPlan.model_validate(data)
    valid_keys = {ref.key for ref in workflow.stages}
    warnings = check_plan(plan, target_seconds, valid_keys)
    errors = plan_errors(plan, target_seconds)
    content = plan.model_dump()
    content["stage_plan"] = [stage for stage in content["stage_plan"] if stage["stage_key"] in valid_keys]
    content["concept"] = {"id": concept["id"], "title": concept["title"], "logline": concept["logline"]}
    content["validation"] = {
        "errors": errors,
        "warnings": warnings,
        "scene_total_seconds": sum(scene.duration_seconds for scene in plan.scenes),
        "target_seconds": target_seconds,
    }
    return content


# ----------------------------------------------------------------- state

def _serialize_output(output: DirectorOutput | None, current_brief_version: int | None) -> dict | None:
    if output is None:
        return None
    return {
        "id": output.id,
        "kind": output.kind,
        "version": output.version,
        "status": output.status,
        "brief_version": output.brief_version,
        "stale": current_brief_version is not None and output.brief_version != current_brief_version,
        "based_on_output_id": output.based_on_output_id,
        "selected_concept_id": output.selected_concept_id,
        "job_id": output.job_id,
        "model_id": output.model_id,
        "direction": output.direction,
        "content": output.content,
        "created_at": output.created_at,
        "approved_at": output.approved_at,
    }


def director_state(db: Session, project: Project) -> dict:
    from app.ai.jobs import serialize_job

    workflow = _workflow(project)
    director = workflow.director
    enabled = bool(director and director.enabled)
    brief = approved_brief(db, project)
    brief_version = brief.version if brief else None

    stage_key = director.concept_stage if director else None
    stage = _stage(db, project.id, stage_key) if stage_key else None

    last_job = db.scalars(
        select(GenerationJob)
        .where(GenerationJob.project_id == project.id, GenerationJob.task.in_(DIRECTOR_TASKS))
        .order_by(GenerationJob.created_at.desc())
        .limit(1)
    ).first()

    selection = selected_concept(db, project)
    history = db.scalars(
        select(DirectorOutput)
        .where(DirectorOutput.project_id == project.id)
        .order_by(DirectorOutput.created_at.desc())
        .limit(30)
    )

    return {
        "project_id": project.id,
        "workflow_id": workflow.id,
        "workflow_name": workflow.name,
        "enabled": enabled,
        "disabled_reason": None if enabled else (
            (director.disabled_reason if director else None)
            or f"The AI Director is not enabled for the {workflow.name} workflow."
        ),
        "concept_stage": stage_key,
        "concept_stage_status": stage.status if stage else None,
        "locked": bool(stage and stage.status in LOCKED_STAGE_STATUSES),
        "brief": {
            "approved": brief is not None,
            "version": brief_version,
            "data": brief.data if brief else None,
        },
        "last_job": serialize_job(last_job) if last_job else None,
        "concepts": _serialize_output(_latest(db, project.id, OUTPUT_CONCEPTS), brief_version),
        "selected": (
            {"output_id": selection[0].id, "concept": selection[1]} if selection else None
        ),
        "plan": _serialize_output(_latest(db, project.id, OUTPUT_PLAN), brief_version),
        "approved_plan_id": (plan.id if (plan := approved_plan(db, project)) else None),
        "history": [
            {
                "id": o.id, "kind": o.kind, "version": o.version, "status": o.status,
                "brief_version": o.brief_version, "created_at": o.created_at, "model_id": o.model_id,
            }
            for o in history
        ],
    }
