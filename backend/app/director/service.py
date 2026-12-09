"""
AI Director service (shared engine, workflow-independent).

Flow:  approved brief -> concept set (draft) -> person reviews, edits, refines (concepts.py keeps every version)
       -> person approves one exact concept version -> production plan (draft) from that version
       -> person approves the plan.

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
from app.director import concepts as cv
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
    single_concept_json_schema,
)
from app.models import DirectorConceptVersion, DirectorOutput, GenerationJob, Project, ProjectBrief, ProjectStage
from app.models.ai_job import JOB_FAILED, JOB_QUEUED, JOB_RUNNING, JOB_SUCCEEDED
from app.models.director import (
    APPROVED,
    DRAFT,
    OUTPUT_CONCEPTS,
    OUTPUT_PLAN,
    SOURCE_AI_GENERATED,
    SOURCE_AI_REFINED,
    SOURCE_AI_REGENERATED,
    SUPERSEDED,
    VERSION_PROPOSED,
    VERSION_REJECTED,
    VERSION_SAVED,
)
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
    """The approved concept set and the exact approved concept version, if it matches the current approved brief.

    The concept dict carries id, version and version_id plus every (possibly edited) field of that version."""
    output = _latest(db, project.id, OUTPUT_CONCEPTS, APPROVED)
    brief = approved_brief(db, project)
    if output is None or brief is None or output.brief_version != brief.version:
        return None
    if output.selected_concept_version_id:
        version = db.get(DirectorConceptVersion, output.selected_concept_version_id)
        if version is None or version.output_id != output.id or version.status != VERSION_SAVED:
            return None
        return output, cv.concept_dict(version)
    # concept sets approved before concept versions existed (normally backfilled by migration 0015)
    concept = next((c for c in output.content.get("concepts", []) if c["id"] == output.selected_concept_id), None)
    return (output, {**concept, "version": 1, "version_id": None}) if concept else None


def _plan_matches(plan: DirectorOutput, concept_output: DirectorOutput, concept: dict) -> bool:
    """A plan belongs to the approved concept only if it was made from that exact version."""
    made_from = plan.content.get("concept", {})
    if plan.based_on_output_id != concept_output.id or made_from.get("id") != concept["id"]:
        return False
    plan_version_id = made_from.get("version_id")
    if plan_version_id is None:
        # plans made before concept versions existed were made from the original (version 1)
        return concept.get("version") == 1
    return plan_version_id == concept.get("version_id")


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
    if not _plan_matches(plan, concept_output, concept):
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


def select_concept(
    db: Session, project: Project, output_id: int, concept_id: str, version_id: int | None = None
) -> DirectorOutput:
    """Approve one exact concept version (by default the concept's current version)."""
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
    cv.ensure_versions(db, output)
    if version_id is None:
        version = cv.current_version(db, output.id, concept_id)
        if version is None:
            raise DirectorError(f"Concept '{concept_id}' is not in this set.", 404)
    else:
        version = db.get(DirectorConceptVersion, version_id)
        if version is None or version.output_id != output.id or version.concept_id != concept_id:
            raise DirectorError(f"Version not found for concept '{concept_id}'.", 404)
        if version.status == VERSION_PROPOSED:
            raise DirectorError("Accept or reject this AI revision before approving it.")
        if version.status == VERSION_REJECTED:
            raise DirectorError("This AI revision was rejected and cannot be approved. Restore it first if you want it.")

    changed = (output.selected_concept_id != concept_id or output.selected_concept_version_id != version.id
               or output.status != APPROVED)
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
    output.selected_concept_version_id = version.id
    output.approved_at = utc_now()
    if version.approved_at is None or changed:
        version.approved_at = output.approved_at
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
                "concept_version_id": concept.get("version_id"),
                "concept_version": concept.get("version"),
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
    if not _plan_matches(plan, concept_output, concept):
        raise DirectorError(
            f"This plan was made from an earlier version of {concept['id']}; version {concept.get('version')} is "
            "approved now. Generate a plan for the approved version.")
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
        if meta.get("kind") in ("concept_refine", "concept_regenerate"):
            _store_concept_revision(db, job, meta)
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
                version = db.get(DirectorConceptVersion, meta["concept_version_id"]) if meta.get("concept_version_id") else None
                if version is not None:
                    concept = cv.concept_dict(version)
                else:
                    concept = next(
                        (c for c in (concept_output.content.get("concepts", []) if concept_output else [])
                         if c["id"] == meta["concept_id"]),
                        None,
                    )
                    if concept is not None:
                        concept = {**concept, "version": 1, "version_id": None}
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
        db.flush()
        if output.kind == OUTPUT_CONCEPTS:
            for concept in output.content["concepts"]:
                cv.add_generated_version(
                    db, output, concept["id"], {k: v for k, v in concept.items() if k != "id"},
                    source=SOURCE_AI_GENERATED, status=VERSION_SAVED, summary="Original AI generation",
                    instruction=output.direction, based_on=None, job_id=job.id, model_id=job.model_id)
        db.commit()


def _store_concept_revision(db: Session, job: GenerationJob, meta: dict) -> None:
    """Improve with AI -> a proposed version; Regenerate -> a new current version. Nothing is overwritten."""
    output = db.get(DirectorOutput, meta["output_id"])
    try:
        if output is None:
            raise ValueError("the concept set no longer exists")
        body, summary = cv.normalise_refined(job.result_json)
    except (ValidationError, ValueError, TypeError, KeyError) as exc:
        job.status = JOB_FAILED
        job.error_code = "invalid_output"
        job.error_message = f"The model's output did not meet the director's requirements: {_short(exc)}"
        db.commit()
        return
    refine = meta["kind"] == "concept_refine"
    cv.add_generated_version(
        db, output, meta["concept_id"], body,
        source=SOURCE_AI_REFINED if refine else SOURCE_AI_REGENERATED,
        status=VERSION_PROPOSED if refine else VERSION_SAVED,
        summary=summary or ("AI revision" if refine else "Regenerated by AI"),
        instruction=meta.get("instruction", ""), based_on=meta.get("base_version_id"),
        job_id=job.id, model_id=job.model_id)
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
    content["concept"] = {"id": concept["id"], "title": concept["title"], "logline": concept["logline"],
                          "version": concept.get("version", 1), "version_id": concept.get("version_id")}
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


def _active_concept_job(db: Session, project_id: int) -> dict | None:
    job = _active_job(db, project_id)
    if job is None:
        return None
    meta = (job.request.get("metadata") or {}).get("director") or {}
    return {"job_id": job.id, "kind": meta.get("kind"), "concept_id": meta.get("concept_id"), "status": job.status}


def director_state(db: Session, project: Project) -> dict:
    from app.ai.jobs import serialize_job

    latest_concepts = _latest(db, project.id, OUTPUT_CONCEPTS)
    if latest_concepts is not None:
        cv.ensure_versions(db, latest_concepts)
        db.commit()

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
        "concepts": _serialize_output(latest_concepts, brief_version),
        "concept_versions": cv.concepts_state(db, latest_concepts) if latest_concepts else [],
        "active_concept_job": _active_concept_job(db, project.id),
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


# ----------------------------------------------------------------- concept editing (see concepts.py)

def _concept_set(db: Session, project: Project, output_id: int) -> tuple[DirectorOutput, WorkflowDefinition]:
    workflow = _workflow(project)
    _require_enabled(workflow)
    brief = _require_brief(db, project)
    _require_unlocked(db, project, workflow)
    output = db.get(DirectorOutput, output_id)
    if output is None:
        raise DirectorError("Concept set not found.", 404)
    try:
        cv.require_editable(db, project, output, brief.version)
    except cv.ConceptError as exc:
        raise DirectorError(exc.message, exc.status_code) from exc
    return output, workflow


def _concept_call(fn, *args, **kwargs):
    try:
        return fn(*args, **kwargs)
    except cv.ConceptError as exc:
        raise DirectorError(exc.message, exc.status_code) from exc


def edit_concept(db: Session, project: Project, output_id: int, concept_id: str, content: dict, summary: str = "",
                 base_version_id: int | None = None) -> DirectorConceptVersion:
    output, _ = _concept_set(db, project, output_id)
    version = _concept_call(cv.save_edit, db, output, concept_id, content, summary, base_version_id)
    project.updated_at = utc_now()
    db.commit()
    return version


def decide_revision(db: Session, project: Project, output_id: int, version_id: int, accept: bool):
    output, _ = _concept_set(db, project, output_id)
    return _concept_call(cv.decide_proposal, db, output, version_id, accept)


def restore_concept_version(db: Session, project: Project, output_id: int, version_id: int):
    output, _ = _concept_set(db, project, output_id)
    return _concept_call(cv.restore, db, output, version_id)


def duplicate_concept(db: Session, project: Project, output_id: int, version_id: int):
    output, _ = _concept_set(db, project, output_id)
    return _concept_call(cv.duplicate, db, output, version_id)


def compare_concept_versions(db: Session, project: Project, output_id: int, a: int, b: int) -> dict:
    output = db.get(DirectorOutput, output_id)
    if output is None or output.project_id != project.id or output.kind != OUTPUT_CONCEPTS:
        raise DirectorError("Concept set not found.", 404)
    va, vb = db.get(DirectorConceptVersion, a), db.get(DirectorConceptVersion, b)
    if va is None or vb is None or va.output_id != output.id or vb.output_id != output.id:
        raise DirectorError("Version not found.", 404)
    if va.concept_id != vb.concept_id:
        raise DirectorError("Compare two versions of the same concept.", 422)
    return cv.compare(va, vb)


def start_refine(db: Session, project: Project, output_id: int, concept_id: str, instruction: str) -> GenerationJob:
    output, workflow = _concept_set(db, project, output_id)
    if not instruction.strip():
        raise DirectorError("Say what the AI should change.", 422)
    current = cv.current_version(db, output.id, concept_id)
    if current is None:
        raise DirectorError(f"Concept '{concept_id}' is not in this set.", 404)
    if cv.pending_proposal(db, output.id, concept_id):
        raise DirectorError("Accept or reject the pending AI revision of this concept first.")
    if _active_job(db, project.id):
        raise DirectorError("The AI Director is already working on this project. Wait for it to finish.")
    brief = approved_brief(db, project)
    return create_text_job(
        db,
        task="creative_concept",
        system=prompts.system_prompt(workflow),
        prompt=prompts.refine_prompt(workflow, project.title, brief.data, cv.concept_dict(current), instruction),
        json_schema=single_concept_json_schema(),
        project_id=project.id,
        metadata={"director": {"kind": "concept_refine", "output_id": output.id, "concept_id": concept_id,
                               "base_version_id": current.id, "base_version": current.version,
                               "instruction": instruction.strip()[:2000]}},
    )


def start_regenerate(db: Session, project: Project, output_id: int, concept_id: str, direction: str = "") -> GenerationJob:
    output, workflow = _concept_set(db, project, output_id)
    current = cv.current_version(db, output.id, concept_id)
    if current is None:
        raise DirectorError(f"Concept '{concept_id}' is not in this set.", 404)
    if _active_job(db, project.id):
        raise DirectorError("The AI Director is already working on this project. Wait for it to finish.")
    others = [item["current"]["content"] for item in cv.concepts_state(db, output)
              if item["concept_id"] != concept_id and item["current"]]
    brief = approved_brief(db, project)
    return create_text_job(
        db,
        task="creative_concept",
        system=prompts.system_prompt(workflow),
        prompt=prompts.regenerate_prompt(workflow, project.title, brief.data, others, current.content, direction),
        json_schema=single_concept_json_schema(1500),
        project_id=project.id,
        metadata={"director": {"kind": "concept_regenerate", "output_id": output.id, "concept_id": concept_id,
                               "base_version_id": current.id, "base_version": current.version,
                               "instruction": direction.strip()[:2000]}},
    )
