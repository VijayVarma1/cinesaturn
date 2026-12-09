from datetime import datetime

from sqlalchemy import JSON, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.core.types import UTCDateTime
from app.models.project import utc_now

OUTPUT_CONCEPTS = "concepts"
OUTPUT_PLAN = "production_plan"

DRAFT = "draft"
APPROVED = "approved"
SUPERSEDED = "superseded"


class DirectorOutput(Base):
    """
    A versioned AI Director draft (a set of concepts, or a production plan).

    Drafts become production material only when a person approves them:
    selecting a concept approves that concept set; approving a plan
    approves the plan. Each output records the brief version it was
    generated from, so a later brief change marks it stale.
    """

    __tablename__ = "director_outputs"
    __table_args__ = (UniqueConstraint("project_id", "kind", "version", name="uq_director_output_version"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(Integer, ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(32))
    version: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(16), default=DRAFT)
    brief_version: Mapped[int] = mapped_column(Integer)
    based_on_output_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    selected_concept_id: Mapped[str | None] = mapped_column(String(16), nullable=True)
    # The exact concept version a person approved (DirectorConceptVersion.id). Null only for concept sets approved
    # before concept versions existed; migration 0015 fills it for those.
    selected_concept_version_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    job_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    model_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    direction: Mapped[str] = mapped_column(String(2000), default="")
    content: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utc_now)
    approved_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)


# Concept versions -------------------------------------------------------------------------------------------------

VERSION_PROPOSED = "proposed"   # an AI revision waiting for a person to accept or reject it
VERSION_SAVED = "saved"         # part of the concept's history; the most recently saved one is the current version
VERSION_REJECTED = "rejected"   # an AI revision a person rejected (kept for the record)

SOURCE_AI_GENERATED = "ai_generated"
SOURCE_USER_EDITED = "user_edited"
SOURCE_AI_REFINED = "ai_refined"
SOURCE_AI_REGENERATED = "ai_regenerated"
SOURCE_DUPLICATED = "duplicated"
SOURCE_RESTORED = "restored"


class DirectorConceptVersion(Base):
    """
    One immutable version of one concept in a concept set.

    The concept set (DirectorOutput, kind "concepts") keeps the model's original output untouched; every concept
    starts here as version 1 (ai_generated). Edits, AI refinements, regenerations and restores add versions; nothing
    is overwritten. Approving a concept approves one exact version (DirectorOutput.selected_concept_version_id).
    """

    __tablename__ = "director_concept_versions"
    __table_args__ = (UniqueConstraint("output_id", "concept_id", "version", name="uq_director_concept_version"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(Integer, ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    output_id: Mapped[int] = mapped_column(Integer, ForeignKey("director_outputs.id", ondelete="CASCADE"), index=True)
    concept_id: Mapped[str] = mapped_column(String(16))
    version: Mapped[int] = mapped_column(Integer)
    source: Mapped[str] = mapped_column(String(24))
    status: Mapped[str] = mapped_column(String(16), default=VERSION_SAVED)
    content: Mapped[dict] = mapped_column(JSON, default=dict)
    summary: Mapped[str] = mapped_column(String(500), default="")
    instruction: Mapped[str] = mapped_column(String(2000), default="")
    based_on_version_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    job_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    model_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utc_now)
    saved_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    decided_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    approved_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
