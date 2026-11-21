"""
Screenplay engine (shared, workflow-independent).

Input: the approved AI Director production plan (and its concept).
Output: a versioned screenplay, written one scene per model request so
each request fits the model's context and any scene can be revised alone.

Rules
- A screenplay can only be started from the currently approved plan.
- Scenes can be regenerated (with notes) or edited by hand while draft.
- Approval requires every scene ready, no blocking errors, and explicit
  acknowledgement of any warnings. Approval freezes the version.
- A screenplay made from an older plan or brief no longer satisfies the
  stage gate (stale).
"""

from pydantic import ValidationError
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.ai.jobs import create_text_job, run_job
from app.core.database import SessionLocal
from app.director.service import _stage, approved_brief, approved_plan, selected_concept
from app.models import DirectorOutput, GenerationJob, Project
from app.models.ai_job import JOB_SUCCEEDED
from app.models.project import utc_now
from app.models.screenplay import (
    GEN_COMPLETE,
    GEN_GENERATING,
    GEN_INCOMPLETE,
    SCENE_FAILED,
    SCENE_GENERATING,
    SCENE_PENDING,
    SCENE_READY,
    SP_APPROVED,
    SP_DRAFT,
    SP_SUPERSEDED,
    Screenplay,
    ScreenplayScene,
)
from app.screenplay import prompts
from app.screenplay.schemas import SceneContent, check_scene, scene_json_schema, to_fountain
from app.workflows.registry import get_workflow
from app.workflows.stages import APPROVED as STAGE_APPROVED
from app.workflows.stages import COMPLETED, IN_REVIEW
from app.core.logging import get_logger

_log = get_logger("screenplay.service")

SCREENPLAY_STAGE = "screenplay"
LOCKED = {IN_REVIEW, STAGE_APPROVED, COMPLETED}
MAX_HISTORY = 10


class ScreenplayError(Exception):
    def __init__(self, message: str, status_code: int = 409):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


# ------------------------------------------------------------------ lookups

def _require_unlocked(db: Session, project: Project) -> None:
    stage = _stage(db, project.id, SCREENPLAY_STAGE)
    if stage is not None and stage.status in LOCKED:
        raise ScreenplayError("The Screenplay stage is in review or approved. Reopen it to make changes.")


def _require_plan(db: Session, project: Project) -> DirectorOutput:
    plan = approved_plan(db, project)
    if plan is None:
        raise ScreenplayError(
            "A screenplay is written from an approved production plan. Approve one in the AI Director first."
        )
    return plan


def _latest(db: Session, project_id: int, status: str | None = None) -> Screenplay | None:
    query = select(Screenplay).where(Screenplay.project_id == project_id)
    if status:
        query = query.where(Screenplay.status == status)
    return db.scalars(query.order_by(Screenplay.version.desc()).limit(1)).first()


def _get(db: Session, project: Project, screenplay_id: int) -> Screenplay:
    screenplay = db.get(Screenplay, screenplay_id)
    if screenplay is None or screenplay.project_id != project.id:
        raise ScreenplayError("Screenplay not found.", 404)
    return screenplay


def _scene(screenplay: Screenplay, number: int) -> ScreenplayScene:
    scene = next((s for s in screenplay.scenes if s.number == number), None)
    if scene is None:
        raise ScreenplayError(f"Scene {number} not found.", 404)
    return scene


def _busy(screenplay: Screenplay) -> bool:
    return screenplay.generation_status == GEN_GENERATING or any(
        s.status in (SCENE_PENDING, SCENE_GENERATING) for s in screenplay.scenes
    )


def is_current(db: Session, project: Project, screenplay: Screenplay) -> bool:
    plan = approved_plan(db, project)
    return plan is not None and screenplay.plan_output_id == plan.id and screenplay.brief_version == plan.brief_version


def approved_screenplay(db: Session, project: Project) -> Screenplay | None:
    screenplay = _latest(db, project.id, SP_APPROVED)
    return screenplay if screenplay and is_current(db, project, screenplay) else None


def _known_characters(screenplay: Screenplay, db: Session) -> set[str]:
    plan = db.get(DirectorOutput, screenplay.plan_output_id)
    return {c["name"] for c in (plan.content.get("characters", []) if plan else [])}


def scene_checks(scene: ScreenplayScene, known: set[str], previous: ScreenplayScene | None = None) -> dict:
    if scene.status != SCENE_READY or not scene.content:
        return {"errors": [], "warnings": [], "estimated_seconds": None}
    prev_content = (
        SceneContent.model_validate(previous.content)
        if previous is not None and previous.status == SCENE_READY and previous.content else None
    )
    return check_scene(
        SceneContent.model_validate(scene.content), scene.plan_scene["duration_seconds"], known, prev_content
    )


def _with_previous(screenplay: Screenplay):
    ordered = sorted(screenplay.scenes, key=lambda s: s.number)
    return zip(ordered, [None] + ordered[:-1])


# ------------------------------------------------------------------ actions

def start_screenplay(db: Session, project: Project) -> Screenplay:
    plan = _require_plan(db, project)
    _require_unlocked(db, project)
    latest = _latest(db, project.id)
    if latest is not None and _busy(latest):
        raise ScreenplayError("A screenplay is already being written for this project.")

    version = (db.scalar(select(func.max(Screenplay.version)).where(Screenplay.project_id == project.id)) or 0) + 1
    screenplay = Screenplay(
        project_id=project.id,
        version=version,
        status=SP_DRAFT,
        generation_status=GEN_GENERATING,
        brief_version=plan.brief_version,
        plan_output_id=plan.id,
        title=plan.content.get("title") or project.title,
    )
    for scene in plan.content.get("scenes", []):
        screenplay.scenes.append(
            ScreenplayScene(number=scene["number"], plan_scene=scene, status=SCENE_PENDING, history=[])
        )
    # Older drafts are replaced by this one.
    for old in db.scalars(select(Screenplay).where(Screenplay.project_id == project.id, Screenplay.status == SP_DRAFT)):
        old.status = SP_SUPERSEDED
    db.add(screenplay)
    project.updated_at = utc_now()
    db.commit()
    db.refresh(screenplay)
    return screenplay


def request_revision(db: Session, project: Project, screenplay_id: int, number: int, notes: str) -> ScreenplayScene:
    _require_unlocked(db, project)
    screenplay = _get(db, project, screenplay_id)
    if screenplay.status != SP_DRAFT:
        raise ScreenplayError("Only a draft screenplay can be revised. Generate a new version.")
    if _busy(screenplay):
        raise ScreenplayError("Wait for the current writing to finish.")
    if not notes.strip():
        raise ScreenplayError("Describe what should change in this scene.", 422)
    scene = _scene(screenplay, number)
    scene.status = SCENE_PENDING
    scene.error = None
    scene.history = _with_history(scene)
    scene.plan_scene = {**scene.plan_scene, "_revision_notes": notes.strip()[:2000]}
    db.commit()
    db.refresh(scene)
    return scene


def edit_scene(db: Session, project: Project, screenplay_id: int, number: int, data: dict) -> ScreenplayScene:
    _require_unlocked(db, project)
    screenplay = _get(db, project, screenplay_id)
    if screenplay.status != SP_DRAFT:
        raise ScreenplayError("Only a draft screenplay can be edited.")
    if _busy(screenplay):
        raise ScreenplayError("Wait for the current writing to finish.")
    scene = _scene(screenplay, number)
    try:
        content = SceneContent.model_validate(data)
    except ValidationError as exc:
        first = exc.errors()[0]
        raise ScreenplayError(
            f"Invalid scene: {'.'.join(str(p) for p in first['loc'])}: {first['msg']}", 422
        ) from exc
    scene.history = _with_history(scene)
    scene.content = content.model_dump()
    scene.status = SCENE_READY
    scene.error = None
    scene.revision += 1
    scene.edited_by = "user"
    db.commit()
    db.refresh(scene)
    return scene


def approve(db: Session, project: Project, screenplay_id: int, acknowledge_warnings: bool) -> Screenplay:
    _require_unlocked(db, project)
    screenplay = _get(db, project, screenplay_id)
    if screenplay.status != SP_DRAFT:
        raise ScreenplayError("Only a draft screenplay can be approved.")
    if not is_current(db, project, screenplay):
        raise ScreenplayError("This screenplay was written from an older plan or brief. Generate a new version.")
    if _busy(screenplay):
        raise ScreenplayError("Wait for the current writing to finish.")
    not_ready = [s.number for s in screenplay.scenes if s.status != SCENE_READY]
    if not_ready:
        raise ScreenplayError(f"Scenes not written yet: {', '.join(map(str, not_ready))}. Regenerate them first.")

    known = _known_characters(screenplay, db)
    errors, warnings = [], []
    for scene, previous in _with_previous(screenplay):
        checks = scene_checks(scene, known, previous)
        errors += [f"Scene {scene.number}: {e}" for e in checks["errors"]]
        warnings += [f"Scene {scene.number}: {w}" for w in checks["warnings"]]
    if errors:
        raise ScreenplayError("Blocking problems: " + " ".join(errors))
    if warnings and not acknowledge_warnings:
        raise ScreenplayError(
            f"The screenplay has {len(warnings)} warning(s). Review them and confirm you accept them to approve.", 428
        )

    for other in db.scalars(
        select(Screenplay).where(
            Screenplay.project_id == project.id, Screenplay.status == SP_APPROVED, Screenplay.id != screenplay.id
        )
    ):
        other.status = SP_SUPERSEDED
    screenplay.status = SP_APPROVED
    screenplay.approved_at = utc_now()
    screenplay.approval = {
        "warnings_acknowledged": warnings,
        "acknowledged_at": screenplay.approved_at.isoformat() if warnings else None,
    }
    project.updated_at = utc_now()
    db.commit()
    db.refresh(screenplay)
    return screenplay


def _with_history(scene: ScreenplayScene) -> list:
    if not scene.content:
        return list(scene.history or [])
    entry = {
        "revision": scene.revision,
        "edited_by": scene.edited_by,
        "content": scene.content,
        "saved_at": utc_now().isoformat(),
    }
    return ([entry] + list(scene.history or []))[:MAX_HISTORY]


# ------------------------------------------------------------------ writing

def run_screenplay_writing(screenplay_id: int, session_factory=SessionLocal) -> None:
    """Write every pending scene in order. Runs in the background."""
    while True:
        with session_factory() as db:
            screenplay = db.get(Screenplay, screenplay_id)
            if screenplay is None or screenplay.status == SP_SUPERSEDED:
                return
            scene = next((s for s in screenplay.scenes if s.status == SCENE_PENDING), None)
            if scene is None:
                failed = any(s.status == SCENE_FAILED for s in screenplay.scenes)
                screenplay.generation_status = GEN_INCOMPLETE if failed else GEN_COMPLETE
                db.commit()
                return
            screenplay.generation_status = GEN_GENERATING
            scene.status = SCENE_GENERATING
            db.commit()
            job_id = _create_scene_job(db, screenplay, scene)
            scene_id = scene.id

        if job_id:
            run_job(job_id, session_factory)
        _store_scene_result(scene_id, job_id, session_factory)


def _create_scene_job(db: Session, screenplay: Screenplay, scene: ScreenplayScene) -> str | None:
    project = db.get(Project, screenplay.project_id)
    workflow = get_workflow(project.workflow_id)
    plan = db.get(DirectorOutput, screenplay.plan_output_id)
    selection = selected_concept(db, project)
    concept = selection[1] if selection else plan.content.get("concept", {})
    brief = approved_brief(db, project)

    scenes = sorted(screenplay.scenes, key=lambda s: s.number)
    index = scenes.index(scene)
    previous = scenes[index - 1] if index > 0 else None
    following = scenes[index + 1] if index + 1 < len(scenes) else None
    previous_ending = None
    if previous and previous.status == SCENE_READY and previous.content:
        last = previous.content["elements"][-2:]
        previous_ending = " / ".join(e["text"] for e in last)

    notes = scene.plan_scene.get("_revision_notes")
    plan_scene = {k: v for k, v in scene.plan_scene.items() if not k.startswith("_")}
    try:
        job = create_text_job(
            db,
            task="screenplay",
            system=prompts.system_prompt(workflow),
            prompt=prompts.scene_prompt(
                title=screenplay.title,
                concept=concept,
                plan=plan.content,
                scene=plan_scene,
                previous_scene=previous.plan_scene if previous else None,
                previous_ending=previous_ending,
                next_scene=following.plan_scene if following else None,
                language=(brief.data.get("language") if brief else None),
                revision_notes=notes,
                current_text=prompts.scene_as_text(scene.content) if (notes and scene.content) else None,
            ),
            json_schema=scene_json_schema(),
            project_id=project.id,
            metadata={"screenplay": {"screenplay_id": screenplay.id, "scene": scene.number}},
        )
    except Exception as exc:  # configuration problem: record on the scene, keep going
        _log.exception("Scene job could not be queued (%s)", type(exc).__name__)
        scene.status = SCENE_FAILED
        scene.error = str(exc)[:500]
        db.commit()
        return None
    scene.job_id = job.id
    db.commit()
    return job.id


def _store_scene_result(scene_id: int, job_id: str | None, session_factory) -> None:
    with session_factory() as db:
        scene = db.get(ScreenplayScene, scene_id)
        if scene is None or scene.status != SCENE_GENERATING:
            return
        job = db.get(GenerationJob, job_id) if job_id else None
        if job is None or job.status != JOB_SUCCEEDED:
            reason = (job.error_message if job else None) or "Generation failed."
            if scene.content:
                # A failed revision keeps the previous, valid version of the scene.
                scene.status = SCENE_READY
                scene.error = f"Revision failed, previous version kept: {reason}"
            else:
                scene.status = SCENE_FAILED
                scene.error = reason
        else:
            try:
                content = SceneContent.model_validate(job.result_json)
            except ValidationError as exc:
                first = exc.errors()[0]
                reason = (
                    "The model's scene did not meet the screenplay format: "
                    f"{'.'.join(str(p) for p in first['loc'])}: {first['msg']}"
                )
                scene.status = SCENE_READY if scene.content else SCENE_FAILED
                scene.error = f"Revision failed, previous version kept: {reason}" if scene.content else reason
            else:
                scene.content = content.model_dump()
                scene.status = SCENE_READY
                scene.error = None
                scene.revision += 1
                scene.edited_by = "ai"
        scene.plan_scene = {k: v for k, v in scene.plan_scene.items() if not k.startswith("_")}
        db.commit()


def recover_interrupted(db: Session) -> int:
    """After a restart, writing that was in progress can never finish."""
    scenes = db.execute(
        update(ScreenplayScene)
        .where(ScreenplayScene.status.in_([SCENE_PENDING, SCENE_GENERATING]))
        .values(status=SCENE_FAILED, error="The backend restarted before this scene was written. Regenerate it.")
    ).rowcount or 0
    db.execute(
        update(Screenplay).where(Screenplay.generation_status == GEN_GENERATING).values(generation_status=GEN_INCOMPLETE)
    )
    db.commit()
    return scenes


def regenerate_failed(db: Session, project: Project, screenplay_id: int) -> Screenplay:
    _require_unlocked(db, project)
    screenplay = _get(db, project, screenplay_id)
    if screenplay.status != SP_DRAFT:
        raise ScreenplayError("Only a draft screenplay can be regenerated.")
    if _busy(screenplay):
        raise ScreenplayError("Wait for the current writing to finish.")
    failed = [s for s in screenplay.scenes if s.status == SCENE_FAILED]
    if not failed:
        raise ScreenplayError("No failed scenes to regenerate.")
    for scene in failed:
        scene.status = SCENE_PENDING
        scene.error = None
    db.commit()
    db.refresh(screenplay)
    return screenplay


# ------------------------------------------------------------------ state & export

def serialize(db: Session, project: Project, screenplay: Screenplay | None) -> dict | None:
    if screenplay is None:
        return None
    known = _known_characters(screenplay, db)
    scenes, total_estimate = [], 0
    errors, warnings = 0, 0
    for scene, previous in _with_previous(screenplay):
        checks = scene_checks(scene, known, previous)
        total_estimate += checks["estimated_seconds"] or 0
        errors += len(checks["errors"])
        warnings += len(checks["warnings"])
        content = scene.content
        if content:
            try:  # apply current normalisation rules to stored scenes as well
                content = SceneContent.model_validate(content).model_dump()
            except ValidationError:
                pass
        scenes.append({
            "number": scene.number,
            "title": scene.plan_scene.get("title"),
            "purpose": scene.plan_scene.get("purpose"),
            "planned_seconds": scene.plan_scene.get("duration_seconds"),
            "status": scene.status,
            "content": content,
            "error": scene.error,
            "revision": scene.revision,
            "edited_by": scene.edited_by,
            "history_count": len(scene.history or []),
            "checks": checks,
        })
    return {
        "id": screenplay.id,
        "version": screenplay.version,
        "status": screenplay.status,
        "generation_status": screenplay.generation_status,
        "title": screenplay.title,
        "plan_output_id": screenplay.plan_output_id,
        "brief_version": screenplay.brief_version,
        "current": is_current(db, project, screenplay),
        "created_at": screenplay.created_at,
        "approved_at": screenplay.approved_at,
        "approval": screenplay.approval,
        "estimated_seconds": total_estimate,
        "planned_seconds": sum(s.plan_scene.get("duration_seconds", 0) for s in screenplay.scenes),
        "error_count": errors,
        "warning_count": warnings,
        "scenes": scenes,
    }


def screenplay_state(db: Session, project: Project) -> dict:
    plan = approved_plan(db, project)
    stage = _stage(db, project.id, SCREENPLAY_STAGE)
    workflow = get_workflow(project.workflow_id)
    has_stage = workflow is not None and any(ref.key == SCREENPLAY_STAGE for ref in workflow.stages)
    latest = _latest(db, project.id)
    approved = approved_screenplay(db, project)
    history = db.scalars(
        select(Screenplay).where(Screenplay.project_id == project.id).order_by(Screenplay.version.desc()).limit(20)
    )
    return {
        "project_id": project.id,
        "workflow_name": workflow.name if workflow else project.workflow_id,
        "has_screenplay_stage": has_stage,
        "plan": (
            {"id": plan.id, "title": plan.content.get("title"), "scene_count": len(plan.content.get("scenes", []))}
            if plan else None
        ),
        "stage_status": stage.status if stage else None,
        "locked": bool(stage and stage.status in LOCKED),
        "screenplay": serialize(db, project, latest),
        "approved_id": approved.id if approved else None,
        "history": [
            {"id": s.id, "version": s.version, "status": s.status, "created_at": s.created_at, "approved_at": s.approved_at}
            for s in history
        ],
    }


def export_fountain(db: Session, project: Project, screenplay_id: int) -> tuple[str, str]:
    screenplay = _get(db, project, screenplay_id)
    scenes = [
        (s.number, SceneContent.model_validate(s.content))
        for s in screenplay.scenes if s.status == SCENE_READY and s.content
    ]
    if not scenes:
        raise ScreenplayError("No written scenes to export yet.")
    text = to_fountain(screenplay.title, scenes)
    safe = "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in screenplay.title)[:60] or "screenplay"
    return text, f"{safe}_v{screenplay.version}.fountain"
