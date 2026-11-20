"""
Creative brief engine (shared by every workflow).

The fields come from the workflow definition (`brief_fields`), so a
new workflow gets a validated, versioned brief without code changes.
Drafts may be incomplete; completeness is reported, and enforced only
by the creative-brief stage's exit condition.
"""

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Project, ProjectBrief, ProjectStage
from app.models.project import utc_now
from app.workflows.registry import BriefField, WorkflowDefinition
from app.workflows.stages import APPROVED, COMPLETED, IN_REVIEW

BRIEF_STAGE_KEY = "creative_brief"
MAX_TEXT = 200
MAX_TEXTAREA = 8000
MAX_LIST_ITEMS = 30
LOCKED_STATUSES = {IN_REVIEW, APPROVED, COMPLETED}


class BriefValidationError(Exception):
    def __init__(self, errors: dict[str, str]):
        super().__init__("; ".join(f"{k}: {v}" for k, v in errors.items()))
        self.errors = errors


class BriefLockedError(Exception):
    pass


def _clean_value(field: BriefField, value):
    """Return the normalised value, or raise ValueError with a reason."""
    if value is None:
        return None

    if field.type in ("text", "textarea", "select", "file"):
        if not isinstance(value, str):
            raise ValueError("must be text")
        value = value.strip()
        if not value:
            return None
        limit = MAX_TEXTAREA if field.type == "textarea" else MAX_TEXT
        if len(value) > limit:
            raise ValueError(f"must be at most {limit} characters")
        if field.type == "select" and value not in field.options:
            raise ValueError(f"must be one of: {', '.join(field.options)}")
        return value

    if field.type == "number":
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError("must be a number")
        return value

    if field.type == "list":
        if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
            raise ValueError("must be a list of text items")
        items = [item.strip() for item in value if item.strip()]
        if len(items) > MAX_LIST_ITEMS:
            raise ValueError(f"must have at most {MAX_LIST_ITEMS} items")
        if any(len(item) > MAX_TEXT for item in items):
            raise ValueError(f"items must be at most {MAX_TEXT} characters")
        return items or None

    raise ValueError(f"unsupported field type '{field.type}'")


def validate_brief_data(workflow: WorkflowDefinition, data: dict) -> dict:
    fields = {field.key: field for field in workflow.brief_fields}
    errors: dict[str, str] = {}
    cleaned: dict = {}

    for key, value in data.items():
        field = fields.get(key)
        if field is None:
            errors[key] = "is not a field of this workflow's brief"
            continue
        try:
            normalised = _clean_value(field, value)
        except ValueError as exc:
            errors[key] = str(exc)
            continue
        if normalised is not None:
            cleaned[key] = normalised

    if errors:
        raise BriefValidationError(errors)
    return cleaned


def missing_required(workflow: WorkflowDefinition, data: dict | None) -> list[str]:
    data = data or {}
    return [field.key for field in workflow.brief_fields if field.required and not data.get(field.key)]


def latest_brief(db: Session, project_id: int) -> ProjectBrief | None:
    return db.scalars(
        select(ProjectBrief)
        .where(ProjectBrief.project_id == project_id)
        .order_by(ProjectBrief.version.desc())
        .limit(1)
    ).first()


def list_versions(db: Session, project_id: int) -> list[ProjectBrief]:
    return list(
        db.scalars(
            select(ProjectBrief)
            .where(ProjectBrief.project_id == project_id)
            .order_by(ProjectBrief.version.desc())
        )
    )


def brief_stage(db: Session, project_id: int) -> ProjectStage | None:
    return db.scalars(
        select(ProjectStage).where(
            ProjectStage.project_id == project_id,
            ProjectStage.stage_key == BRIEF_STAGE_KEY,
        )
    ).first()


def save_brief(
    db: Session,
    project: Project,
    workflow: WorkflowDefinition,
    data: dict,
    notes: str = "",
    source: str = "user",
) -> ProjectBrief:
    stage = brief_stage(db, project.id)
    if stage is not None and stage.status in LOCKED_STATUSES:
        raise BriefLockedError(
            "The creative brief is in review or approved. Reopen the "
            "'Creative brief' stage to revise it."
        )

    cleaned = validate_brief_data(workflow, data)
    current = db.scalar(
        select(func.max(ProjectBrief.version)).where(ProjectBrief.project_id == project.id)
    ) or 0

    brief = ProjectBrief(
        project_id=project.id,
        version=current + 1,
        workflow_id=workflow.id,
        data=cleaned,
        notes=(notes or "").strip()[:2000],
        source=source,
    )
    db.add(brief)
    project.updated_at = utc_now()
    db.commit()
    db.refresh(brief)
    return brief


def mark_latest_approved(db: Session, project_id: int) -> None:
    brief = latest_brief(db, project_id)
    if brief is not None and brief.approved_at is None:
        brief.approved_at = utc_now()


def serialize_brief(brief: ProjectBrief | None, workflow: WorkflowDefinition) -> dict:
    data = brief.data if brief else {}
    return {
        "version": brief.version if brief else 0,
        "data": data,
        "notes": brief.notes if brief else "",
        "source": brief.source if brief else None,
        "created_at": brief.created_at if brief else None,
        "approved_at": brief.approved_at if brief else None,
        "missing_required": missing_required(workflow, data),
        "complete": not missing_required(workflow, data),
        "fields": [field.model_dump() for field in workflow.brief_fields],
    }
