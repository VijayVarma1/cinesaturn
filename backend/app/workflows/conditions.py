"""
Stage exit conditions.

A workflow definition can attach conditions to a stage:

    { "key": "report_ingestion", "exit_conditions": ["source_document_ingested"] }

The stage cannot be submitted for review, completed or approved until
every condition passes. This is what makes a stage's status mean that
the work actually exists, instead of being a manually ticked box.

Stages without conditions are reported as "manual" - their engines are
not built yet, so progress there is tracked by hand and labelled as such.

Each check returns None when satisfied, or a human-readable reason.
"""

from collections.abc import Callable

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Project, ProjectDocument

ConditionCheck = Callable[[Session, Project], "str | None"]


def _brief_complete(db: Session, project: Project) -> str | None:
    # Imported here: creative_briefs depends on the workflow registry,
    # which depends on this module.
    from app.creative_briefs.service import latest_brief, missing_required
    from app.workflows.registry import get_workflow

    workflow = get_workflow(project.workflow_id)
    brief = latest_brief(db, project.id)
    if brief is None:
        return "no creative brief has been saved yet"
    missing = missing_required(workflow, brief.data)
    if missing:
        return f"the brief is missing required fields: {', '.join(missing)}"
    return None


def _source_document_ingested(db: Session, project: Project) -> str | None:
    documents = list(
        db.scalars(select(ProjectDocument).where(ProjectDocument.project_id == project.id))
    )
    if not documents:
        return "no source document has been uploaded"
    if not any(doc.status == "extracted" for doc in documents):
        return "uploaded documents need OCR before their text can be used"
    return None


def _concept_selected(db: Session, project: Project) -> str | None:
    from app.director.service import approved_brief, selected_concept

    if approved_brief(db, project) is None:
        return "the creative brief is not approved"
    if selected_concept(db, project) is None:
        return "no AI Director concept has been selected for the current brief"
    return None


def _production_plan_approved(db: Session, project: Project) -> str | None:
    from app.director.service import approved_plan
    from app.workflows.registry import get_workflow

    workflow = get_workflow(project.workflow_id)
    if workflow is not None and workflow.director.plan_source:
        # the plan comes from another approved source (LFI: the learning narrative), not from a selected concept,
        # exactly as approved_plan() resolves it for the screenplay engine
        if approved_plan(db, project) is None:
            return "no production plan derived from the approved source (for LFI: approve the learning narrative)"
        return None
    reason = _concept_selected(db, project)
    if reason:
        return reason
    if approved_plan(db, project) is None:
        return "no production plan has been approved for the selected concept"
    return None


def _screenplay_approved(db: Session, project: Project) -> str | None:
    from app.screenplay.service import approved_screenplay

    reason = _production_plan_approved(db, project)
    if reason:
        return reason
    if approved_screenplay(db, project) is None:
        return "no approved screenplay for the current production plan"
    return None


def _identities_locked(db: Session, project: Project) -> str | None:
    from app.director.service import approved_plan
    from app.storyboard.service import missing_or_unlocked

    if approved_plan(db, project) is None:
        return "no approved production plan to take characters and locations from"
    missing = missing_or_unlocked(db, project)
    if missing:
        return "visual identities not locked: " + "; ".join(missing)
    return None


def _storyboard_approved(db: Session, project: Project) -> str | None:
    from app.storyboard.service import approved_storyboard

    reason = _screenplay_approved(db, project)
    if reason:
        return reason
    if approved_storyboard(db, project) is None:
        return "no approved storyboard for the current screenplay and visual identities"
    return None


def _images_approved(db: Session, project: Project) -> str | None:
    from app.images.service import all_shots_approved

    reason = _storyboard_approved(db, project)
    return reason or all_shots_approved(db, project)


def _final_qa(db: Session, project: Project) -> str | None:
    from app.editing.final import qa_passed_reason

    return qa_passed_reason(db, project)


def _film_approved(db: Session, project: Project) -> str | None:
    from app.editing.final import film_approved_reason

    return film_approved_reason(db, project)


def _audio_approved(db: Session, project: Project) -> str | None:
    from app.audio.mix import audio_approved_reason

    return audio_approved_reason(db, project)


def _timeline_approved(db: Session, project: Project) -> str | None:
    from app.editing.timeline import timeline_approved_reason

    return _images_approved(db, project) or timeline_approved_reason(db, project)


def _lfi(name: str) -> ConditionCheck:
    def check(db: Session, project: Project) -> str | None:
        from app.lfi.service import condition

        return condition(name)(db, project)
    return check


_LFI_CONDITIONS = {  # implemented by the Industrial Safety LFI domain module (app.lfi)
    "lfi_documents_ingested": "Investigation document(s) uploaded with extractable text",
    "lfi_evidence_extracted": "Evidence has been extracted into the evidence register",
    "lfi_discrepancies_resolved": "Discrepancy analysis run and every discrepancy resolved or dismissed",
    "lfi_evidence_reviewed": "Every evidence item is verified or rejected by a reviewer",
    "lfi_intelligence_approved": "A current incident intelligence record is approved",
    "lfi_narrative_approved": "A learning narrative on the current record is approved (production plan derived)",
    "lfi_screenplay_consistent": "The approved screenplay states no figures absent from the approved record",
}

CONDITIONS: dict[str, tuple[str, ConditionCheck]] = {
    **{name: (text, _lfi(name)) for name, text in _LFI_CONDITIONS.items()},
    "final_render_qa_passed": ("The latest final render passed production QA (no critical problems)", _final_qa),
    "final_film_approved": ("A final film has been watched and approved by a person", _film_approved),
    "audio_approved": ("An audio mix built from approved audio has been rendered, checked and approved", _audio_approved),
    "timeline_approved": ("An edit timeline using only approved images has been approved", _timeline_approved),
    "images_approved": ("Every shot of the approved storyboard has an approved image", _images_approved),
    "identities_locked": ("Every character and location has a locked visual identity", _identities_locked),
    "storyboard_approved": ("A storyboard for the approved screenplay has been approved", _storyboard_approved),
    "screenplay_approved": ("A screenplay written from the approved plan has been approved", _screenplay_approved),
    "concept_selected": ("A concept has been selected in the AI Director", _concept_selected),
    "production_plan_approved": ("A production plan has been approved for the selected concept", _production_plan_approved),
    "brief_complete": ("All required brief fields are filled in", _brief_complete),
    "source_document_ingested": ("A source document has been uploaded and its text extracted", _source_document_ingested),
}


def describe_condition(name: str) -> str:
    return CONDITIONS[name][0]


def failing_conditions(db: Session, project: Project, names: list[str]) -> list[str]:
    reasons = []
    for name in names:
        reason = CONDITIONS[name][1](db, project)
        if reason:
            reasons.append(reason)
    return reasons


def condition_status(db: Session, project: Project, names: list[str]) -> list[dict]:
    result = []
    for name in names:
        reason = CONDITIONS[name][1](db, project)
        result.append({
            "name": name,
            "description": describe_condition(name),
            "satisfied": reason is None,
            "reason": reason,
        })
    return result
