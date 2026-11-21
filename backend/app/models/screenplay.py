from datetime import datetime

from sqlalchemy import JSON, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.core.types import UTCDateTime
from app.models.project import utc_now

# Screenplay status
SP_DRAFT = "draft"
SP_APPROVED = "approved"
SP_SUPERSEDED = "superseded"

# Generation status of a screenplay as a whole
GEN_GENERATING = "generating"
GEN_COMPLETE = "complete"
GEN_INCOMPLETE = "incomplete"  # finished, but some scenes failed

# Scene status
SCENE_PENDING = "pending"
SCENE_GENERATING = "generating"
SCENE_READY = "ready"
SCENE_FAILED = "failed"


class Screenplay(Base):
    """
    One version of a project's screenplay, written from an approved
    production plan. Scenes are generated and revised individually while
    the screenplay is a draft; approval freezes it.
    """

    __tablename__ = "screenplays"
    __table_args__ = (UniqueConstraint("project_id", "version", name="uq_screenplay_version"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(Integer, ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    version: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(16), default=SP_DRAFT)
    generation_status: Mapped[str] = mapped_column(String(16), default=GEN_GENERATING)
    brief_version: Mapped[int] = mapped_column(Integer)
    plan_output_id: Mapped[int] = mapped_column(Integer)
    title: Mapped[str] = mapped_column(String(200))
    approval: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utc_now)
    approved_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)

    scenes: Mapped[list["ScreenplayScene"]] = relationship(
        back_populates="screenplay",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="ScreenplayScene.number",
    )


class ScreenplayScene(Base):
    __tablename__ = "screenplay_scenes"
    __table_args__ = (UniqueConstraint("screenplay_id", "number", name="uq_screenplay_scene_number"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    screenplay_id: Mapped[int] = mapped_column(Integer, ForeignKey("screenplays.id", ondelete="CASCADE"), index=True)
    number: Mapped[int] = mapped_column(Integer)
    plan_scene: Mapped[dict] = mapped_column(JSON)  # snapshot of the plan's scene
    status: Mapped[str] = mapped_column(String(16), default=SCENE_PENDING)
    content: Mapped[dict | None] = mapped_column(JSON, nullable=True)  # {heading, elements[]}
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    job_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    revision: Mapped[int] = mapped_column(Integer, default=0)
    edited_by: Mapped[str | None] = mapped_column(String(8), nullable=True)  # ai | user
    history: Mapped[list] = mapped_column(JSON, default=list)
    updated_at: Mapped[datetime | None] = mapped_column(UTCDateTime, default=utc_now, onupdate=utc_now, nullable=True)

    screenplay: Mapped[Screenplay] = relationship(back_populates="scenes")
