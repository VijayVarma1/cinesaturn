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
    job_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    model_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    direction: Mapped[str] = mapped_column(String(2000), default="")
    content: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utc_now)
    approved_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
