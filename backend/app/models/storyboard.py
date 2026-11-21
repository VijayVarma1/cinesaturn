from datetime import datetime

from sqlalchemy import JSON, Boolean, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.core.types import UTCDateTime
from app.models.project import utc_now

IDENTITY_KINDS = ("character", "location", "prop")


class VisualIdentity(Base):
    """
    The canonical look of one character, location or recurring prop.

    Stored once and referenced by every shot. Image prompts are assembled
    from `prompt_fragment`, never re-described by the model per shot.
    Editing bumps `version`; storyboards record the versions they used.
    """

    __tablename__ = "visual_identities"
    __table_args__ = (UniqueConstraint("project_id", "kind", "name", name="uq_identity_name"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(Integer, ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(16))
    name: Mapped[str] = mapped_column(String(80))
    attributes: Mapped[dict] = mapped_column(JSON, default=dict)
    prompt_fragment: Mapped[str] = mapped_column(String(600))
    reference_asset_ids: Mapped[list] = mapped_column(JSON, default=list)  # filled in Sprint 5
    locked: Mapped[bool] = mapped_column(Boolean, default=False)
    version: Mapped[int] = mapped_column(Integer, default=1)
    source: Mapped[str] = mapped_column(String(8), default="ai")  # ai | user
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utc_now)
    updated_at: Mapped[datetime | None] = mapped_column(UTCDateTime, default=utc_now, onupdate=utc_now, nullable=True)


class Storyboard(Base):
    __tablename__ = "storyboards"
    __table_args__ = (UniqueConstraint("project_id", "version", name="uq_storyboard_version"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(Integer, ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    version: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(16), default="draft")  # draft | approved | superseded
    generation_status: Mapped[str] = mapped_column(String(16), default="generating")
    screenplay_id: Mapped[int] = mapped_column(Integer)
    identity_versions: Mapped[dict] = mapped_column(JSON, default=dict)  # {identity_id: version}
    approval: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utc_now)
    approved_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    # image-spec assembly rules this storyboard was planned with; NULL = pre-Phase-7.2 rules (kept unchanged)
    spec_assembly: Mapped[str | None] = mapped_column(String(8), nullable=True)

    scenes: Mapped[list["StoryboardScene"]] = relationship(
        back_populates="storyboard", cascade="all, delete-orphan", passive_deletes=True,
        order_by="StoryboardScene.number",
    )


class StoryboardScene(Base):
    __tablename__ = "storyboard_scenes"
    __table_args__ = (UniqueConstraint("storyboard_id", "number", name="uq_storyboard_scene_number"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    storyboard_id: Mapped[int] = mapped_column(Integer, ForeignKey("storyboards.id", ondelete="CASCADE"), index=True)
    number: Mapped[int] = mapped_column(Integer)
    source_scene: Mapped[dict] = mapped_column(JSON)  # snapshot: plan scene + screenplay content
    status: Mapped[str] = mapped_column(String(16), default="pending")
    shots: Mapped[list | None] = mapped_column(JSON, nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    job_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    revision: Mapped[int] = mapped_column(Integer, default=0)
    history: Mapped[list] = mapped_column(JSON, default=list)
    updated_at: Mapped[datetime | None] = mapped_column(UTCDateTime, default=utc_now, onupdate=utc_now, nullable=True)

    storyboard: Mapped[Storyboard] = relationship(back_populates="scenes")
