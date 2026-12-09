"""
Concept versions for the AI Director: Generate -> Review -> Edit -> Refine -> Save -> Approve -> Production plan.

Every concept of a concept set is a chain of immutable versions (DirectorConceptVersion):

* version 1 is the model's original output (the concept set's own content is never changed);
* "Save" after editing adds a user_edited version;
* "Improve with AI" adds a *proposed* ai_refined version that a person accepts (it becomes current) or rejects
  (kept, marked rejected) - an AI revision never replaces anything by itself;
* "Regenerate" replaces one concept with a new ai_regenerated version, leaving the other concepts untouched;
* "Restore" copies an older version into a new one, so the original is always recoverable;
* "Duplicate" starts a new concept (next free id) from a version.

The *current* version of a concept is its most recently saved one. Approving approves one exact version; the
production plan is generated from, and checked against, that version. Editing after approval creates a new version
that needs its own approval before it reaches the plan.
"""

from __future__ import annotations

from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.director.schemas import Concept, RefinedConcept
from app.models import DirectorConceptVersion, DirectorOutput, Project
from app.models.director import (
    APPROVED,
    OUTPUT_CONCEPTS,
    SOURCE_AI_GENERATED,
    SOURCE_DUPLICATED,
    SOURCE_RESTORED,
    SOURCE_USER_EDITED,
    SUPERSEDED,
    VERSION_PROPOSED,
    VERSION_REJECTED,
    VERSION_SAVED,
)
from app.models.project import utc_now

MAX_CONCEPTS_PER_SET = 8
EDITABLE_FIELDS = ("title", "logline", "synopsis", "tone", "visual_style", "structure", "key_scenes", "characters",
                   "brief_alignment", "risks")
FIELD_LABELS = {
    "title": "Title", "logline": "Summary (logline)", "synopsis": "Narrative", "tone": "Tone",
    "visual_style": "Visual style", "structure": "Structure", "key_scenes": "Key scenes", "characters": "Characters",
    "brief_alignment": "Fit with the brief", "risks": "Risks and open questions",
}


class ConceptError(Exception):
    def __init__(self, message: str, status_code: int = 409):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


# ----------------------------------------------------------------- reading

def normalise(content: dict) -> dict:
    """Validate concept content (from a person or the model) and return the stored shape (no id, no extras)."""
    try:
        concept = Concept.model_validate({k: content.get(k) for k in EDITABLE_FIELDS if content.get(k) is not None})
    except ValidationError as exc:
        first = exc.errors()[0]
        field = FIELD_LABELS.get(str(first["loc"][0]), str(first["loc"][0])) if first["loc"] else "Concept"
        raise ConceptError(f"{field}: {first['msg']}", 422) from exc
    return concept.model_dump()


def normalise_refined(data) -> tuple[dict, str]:
    refined = RefinedConcept.model_validate(data)
    summary = refined.revision_summary.strip()
    body = refined.model_dump(exclude={"revision_summary"})
    return body, summary


def ensure_versions(db: Session, output: DirectorOutput) -> None:
    """Concept sets made before versions existed (or not yet migrated) get version 1 for each concept."""
    if output.kind != OUTPUT_CONCEPTS:
        return
    existing = set(db.scalars(select(DirectorConceptVersion.concept_id).where(
        DirectorConceptVersion.output_id == output.id)))
    added = False
    for concept in output.content.get("concepts", []):
        cid = concept.get("id")
        if not cid or cid in existing:
            continue
        version = DirectorConceptVersion(
            project_id=output.project_id, output_id=output.id, concept_id=cid, version=1,
            source=SOURCE_AI_GENERATED, status=VERSION_SAVED,
            content={k: v for k, v in concept.items() if k != "id"}, summary="Original AI generation",
            job_id=output.job_id, model_id=output.model_id, created_at=output.created_at, saved_at=output.created_at,
        )
        db.add(version)
        db.flush()
        if output.status == APPROVED and output.selected_concept_id == cid and not output.selected_concept_version_id:
            version.approved_at = output.approved_at
            output.selected_concept_version_id = version.id
        added = True
    if added:
        db.flush()


def versions_of(db: Session, output_id: int, concept_id: str | None = None) -> list[DirectorConceptVersion]:
    query = select(DirectorConceptVersion).where(DirectorConceptVersion.output_id == output_id)
    if concept_id is not None:
        query = query.where(DirectorConceptVersion.concept_id == concept_id)
    return list(db.scalars(query.order_by(DirectorConceptVersion.concept_id, DirectorConceptVersion.version)))


def current_version(db: Session, output_id: int, concept_id: str) -> DirectorConceptVersion | None:
    """The concept's most recently saved version."""
    return db.scalars(
        select(DirectorConceptVersion).where(
            DirectorConceptVersion.output_id == output_id, DirectorConceptVersion.concept_id == concept_id,
            DirectorConceptVersion.status == VERSION_SAVED,
        ).order_by(DirectorConceptVersion.saved_at.desc(), DirectorConceptVersion.version.desc()).limit(1)
    ).first()


def pending_proposal(db: Session, output_id: int, concept_id: str) -> DirectorConceptVersion | None:
    return db.scalars(
        select(DirectorConceptVersion).where(
            DirectorConceptVersion.output_id == output_id, DirectorConceptVersion.concept_id == concept_id,
            DirectorConceptVersion.status == VERSION_PROPOSED,
        ).order_by(DirectorConceptVersion.version.desc()).limit(1)
    ).first()


def concept_dict(version: DirectorConceptVersion) -> dict:
    """The form downstream code uses: the concept's fields plus id, version and version_id."""
    return {"id": version.concept_id, **version.content, "version": version.version, "version_id": version.id}


def _next_version(db: Session, output_id: int, concept_id: str) -> int:
    current = db.scalar(select(func.max(DirectorConceptVersion.version)).where(
        DirectorConceptVersion.output_id == output_id, DirectorConceptVersion.concept_id == concept_id))
    return (current or 0) + 1


def serialize_version(v: DirectorConceptVersion, approved_id: int | None, current_id: int | None) -> dict:
    return {
        "id": v.id, "concept_id": v.concept_id, "version": v.version, "source": v.source, "status": v.status,
        "summary": v.summary, "instruction": v.instruction, "based_on_version_id": v.based_on_version_id,
        "model_id": v.model_id, "created_at": v.created_at, "saved_at": v.saved_at, "decided_at": v.decided_at,
        "approved_at": v.approved_at, "approved": v.id == approved_id, "current": v.id == current_id,
        "content": v.content,
    }


def concepts_state(db: Session, output: DirectorOutput) -> list[dict]:
    """Per concept: current version, pending AI proposal, approved version and the full history."""
    approved_id = output.selected_concept_version_id if output.status == APPROVED else None
    by_concept: dict[str, list[DirectorConceptVersion]] = {}
    for v in versions_of(db, output.id):
        by_concept.setdefault(v.concept_id, []).append(v)
    order = [c.get("id") for c in output.content.get("concepts", [])]
    order += sorted((cid for cid in by_concept if cid not in order), key=lambda c: (len(c), c))
    result = []
    for cid in order:
        history = by_concept.get(cid)
        if not history:
            continue
        current = current_version(db, output.id, cid)
        proposal = pending_proposal(db, output.id, cid)
        cur_id = current.id if current else None
        result.append({
            "concept_id": cid,
            "current": serialize_version(current, approved_id, cur_id) if current else None,
            "proposal": serialize_version(proposal, approved_id, cur_id) if proposal else None,
            "approved_version_id": approved_id if any(v.id == approved_id for v in history) else None,
            "versions": [serialize_version(v, approved_id, cur_id) for v in reversed(history)],
        })
    return result


# ----------------------------------------------------------------- writing

def require_editable(db: Session, project: Project, output: DirectorOutput, brief_version: int) -> None:
    if output.project_id != project.id or output.kind != OUTPUT_CONCEPTS:
        raise ConceptError("Concept set not found.", 404)
    if output.status == SUPERSEDED:
        raise ConceptError("This concept set has been superseded. Work on the latest concepts.")
    if output.brief_version != brief_version:
        raise ConceptError("These concepts were generated from an older brief. Generate new concepts.")
    ensure_versions(db, output)


def _require_concept(db: Session, output: DirectorOutput, concept_id: str) -> DirectorConceptVersion:
    current = current_version(db, output.id, concept_id)
    if current is None:
        raise ConceptError(f"Concept '{concept_id}' is not in this set.", 404)
    return current


def save_edit(db: Session, output: DirectorOutput, concept_id: str, content: dict, summary: str = "",
              base_version_id: int | None = None) -> DirectorConceptVersion:
    current = _require_concept(db, output, concept_id)
    if base_version_id is not None and base_version_id != current.id:
        raise ConceptError(
            f"{concept_id} changed since you opened it (now version {current.version}). Your text has not been "
            "saved: copy it, reopen the editor and apply it again.")
    body = normalise(content)
    if body == normalise(current.content):
        raise ConceptError("Nothing has changed, so no new version was saved.", 422)
    now = utc_now()
    version = DirectorConceptVersion(
        project_id=output.project_id, output_id=output.id, concept_id=concept_id,
        version=_next_version(db, output.id, concept_id), source=SOURCE_USER_EDITED, status=VERSION_SAVED,
        content=body, summary=(summary.strip()[:500] or _describe_changes(current.content, body)),
        based_on_version_id=current.id, created_at=now, saved_at=now,
    )
    db.add(version)
    db.commit()
    db.refresh(version)
    return version


def add_generated_version(db: Session, output: DirectorOutput, concept_id: str, content: dict, *, source: str,
                          status: str, summary: str, instruction: str, based_on: int | None, job_id: str | None,
                          model_id: str | None) -> DirectorConceptVersion:
    now = utc_now()
    version = DirectorConceptVersion(
        project_id=output.project_id, output_id=output.id, concept_id=concept_id,
        version=_next_version(db, output.id, concept_id), source=source, status=status, content=content,
        summary=summary[:500], instruction=instruction[:2000], based_on_version_id=based_on, job_id=job_id,
        model_id=model_id, created_at=now, saved_at=now if status == VERSION_SAVED else None,
    )
    db.add(version)
    return version


def decide_proposal(db: Session, output: DirectorOutput, version_id: int, accept: bool) -> DirectorConceptVersion:
    version = db.get(DirectorConceptVersion, version_id)
    if version is None or version.output_id != output.id:
        raise ConceptError("Revision not found.", 404)
    if version.status != VERSION_PROPOSED:
        raise ConceptError("This revision has already been decided.")
    now = utc_now()
    version.status = VERSION_SAVED if accept else VERSION_REJECTED
    version.decided_at = now
    if accept:
        version.saved_at = now
    db.commit()
    db.refresh(version)
    return version


def restore(db: Session, output: DirectorOutput, version_id: int) -> DirectorConceptVersion:
    source = db.get(DirectorConceptVersion, version_id)
    if source is None or source.output_id != output.id:
        raise ConceptError("Version not found.", 404)
    current = _require_concept(db, output, source.concept_id)
    if current.id == source.id:
        raise ConceptError(f"Version {source.version} is already the current version.", 422)
    now = utc_now()
    version = DirectorConceptVersion(
        project_id=output.project_id, output_id=output.id, concept_id=source.concept_id,
        version=_next_version(db, output.id, source.concept_id), source=SOURCE_RESTORED, status=VERSION_SAVED,
        content=dict(source.content), summary=f"Restored from version {source.version}",
        based_on_version_id=source.id, created_at=now, saved_at=now,
    )
    db.add(version)
    db.commit()
    db.refresh(version)
    return version


def duplicate(db: Session, output: DirectorOutput, version_id: int) -> DirectorConceptVersion:
    source = db.get(DirectorConceptVersion, version_id)
    if source is None or source.output_id != output.id or source.status == VERSION_REJECTED:
        raise ConceptError("Version not found.", 404)
    taken = set(db.scalars(select(DirectorConceptVersion.concept_id).where(
        DirectorConceptVersion.output_id == output.id)))
    if len(taken) >= MAX_CONCEPTS_PER_SET:
        raise ConceptError(f"A concept set holds at most {MAX_CONCEPTS_PER_SET} concepts.", 422)
    n = 1
    while f"C{n}" in taken:
        n += 1
    now = utc_now()
    content = dict(source.content)
    content["title"] = (f"{content.get('title', '')} (copy)")[:120]
    version = DirectorConceptVersion(
        project_id=output.project_id, output_id=output.id, concept_id=f"C{n}", version=1, source=SOURCE_DUPLICATED,
        status=VERSION_SAVED, content=content, summary=f"Copy of {source.concept_id} version {source.version}",
        based_on_version_id=source.id, created_at=now, saved_at=now,
    )
    db.add(version)
    db.commit()
    db.refresh(version)
    return version


# ----------------------------------------------------------------- comparing

def _as_text(field: str, value) -> str:
    if value is None:
        return ""
    if field == "characters":
        return "\n".join(f"{c.get('name', '')}: {c.get('description', '')}" for c in value)
    if field == "brief_alignment":
        return "\n".join(f"{c.get('brief_field', '')}: {c.get('how_addressed', '')}" for c in value)
    if isinstance(value, list):
        return "\n".join(str(v) for v in value)
    return str(value)


def compare(a: DirectorConceptVersion, b: DirectorConceptVersion) -> dict:
    fields = []
    for field in EDITABLE_FIELDS:
        before, after = _as_text(field, a.content.get(field)), _as_text(field, b.content.get(field))
        fields.append({"field": field, "label": FIELD_LABELS[field], "changed": before != after,
                       "a": before, "b": after})
    return {
        "a": {"id": a.id, "version": a.version, "source": a.source},
        "b": {"id": b.id, "version": b.version, "source": b.source},
        "concept_id": a.concept_id,
        "changed_fields": [f["field"] for f in fields if f["changed"]],
        "fields": fields,
    }


def _describe_changes(before: dict, after: dict) -> str:
    changed = [FIELD_LABELS[f] for f in EDITABLE_FIELDS if _as_text(f, before.get(f)) != _as_text(f, after.get(f))]
    return ("Edited: " + ", ".join(changed)) if changed else "Edited"
