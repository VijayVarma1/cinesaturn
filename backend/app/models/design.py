"""Poster & Banner Studio records (migration 0017). Additive: no existing table is changed.

A design may stand alone (project_id NULL) or belong to a project of any workflow. Its files live in the design's
own folder under the data root (DATA_DIR/design/design_<id>/); exports added to a project also become Asset rows
there, so they appear in that project's Asset Library."""
from datetime import datetime

from sqlalchemy import JSON, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.core.types import UTCDateTime
from app.models.project import utc_now


class DesignDocument(Base):
    __tablename__ = "design_documents"

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(200))
    category: Mapped[str] = mapped_column(String(40), default="custom")
    project_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("projects.id", ondelete="SET NULL"),
                                                   nullable=True, index=True)
    format_id: Mapped[str | None] = mapped_column(String(40), nullable=True)
    quality: Mapped[str] = mapped_column(String(16), default="sd")
    style: Mapped[str | None] = mapped_column(String(40), nullable=True)
    status: Mapped[str] = mapped_column(String(16), default="draft")        # draft | archived
    brief: Mapped[dict] = mapped_column(JSON, default=dict)
    document: Mapped[dict] = mapped_column(JSON, default=dict)               # the working copy
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utc_now, onupdate=utc_now)


class DesignVersion(Base):
    """A saved, numbered snapshot of a design. Approval belongs to a version and is bound to its content hash."""

    __tablename__ = "design_versions"

    id: Mapped[int] = mapped_column(primary_key=True)
    design_id: Mapped[int] = mapped_column(Integer, ForeignKey("design_documents.id", ondelete="CASCADE"), index=True)
    number: Mapped[int] = mapped_column(Integer)
    label: Mapped[str] = mapped_column(String(200), default="")
    document: Mapped[dict] = mapped_column(JSON, default=dict)
    brief: Mapped[dict] = mapped_column(JSON, default=dict)
    digest: Mapped[str] = mapped_column(String(64))
    preview_path: Mapped[str | None] = mapped_column(String(400), nullable=True)
    status: Mapped[str] = mapped_column(String(16), default="candidate")    # candidate | approved | rejected
    review_note: Mapped[str] = mapped_column(String(1000), default="")
    qa: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utc_now)
    reviewed_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)


class DesignArtwork(Base):
    """One generated (or uploaded) artwork for a design, with the exact request that produced it."""

    __tablename__ = "design_artworks"

    id: Mapped[int] = mapped_column(primary_key=True)
    design_id: Mapped[int] = mapped_column(Integer, ForeignKey("design_documents.id", ondelete="CASCADE"), index=True)
    status: Mapped[str] = mapped_column(String(16), default="queued")       # queued | running | succeeded | failed
    source: Mapped[str] = mapped_column(String(16), default="generated")    # generated | upload
    prompt: Mapped[str] = mapped_column(Text, default="")
    negative_prompt: Mapped[str] = mapped_column(Text, default="")
    model_key: Mapped[str | None] = mapped_column(String(300), nullable=True)
    quality_profile: Mapped[str | None] = mapped_column(String(32), nullable=True)
    quality_level: Mapped[str] = mapped_column(String(16), default="sd")
    seed: Mapped[int | None] = mapped_column(Integer, nullable=True)
    native_width: Mapped[int | None] = mapped_column(Integer, nullable=True)
    native_height: Mapped[int | None] = mapped_column(Integer, nullable=True)
    width: Mapped[int | None] = mapped_column(Integer, nullable=True)       # final (after upscaling)
    height: Mapped[int | None] = mapped_column(Integer, nullable=True)
    native_path: Mapped[str | None] = mapped_column(String(400), nullable=True)
    relative_path: Mapped[str | None] = mapped_column(String(400), nullable=True)   # the file layers use
    sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    generation: Mapped[dict] = mapped_column(JSON, default=dict)
    error: Mapped[str] = mapped_column(String(1000), default="")
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utc_now)
    finished_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)


class DesignExport(Base):
    __tablename__ = "design_exports"

    id: Mapped[int] = mapped_column(primary_key=True)
    design_id: Mapped[int] = mapped_column(Integer, ForeignKey("design_documents.id", ondelete="CASCADE"), index=True)
    version_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    format: Mapped[str] = mapped_column(String(8))
    width: Mapped[int] = mapped_column(Integer)
    height: Mapped[int] = mapped_column(Integer)
    dpi: Mapped[int | None] = mapped_column(Integer, nullable=True)
    relative_path: Mapped[str] = mapped_column(String(400))
    bytes: Mapped[int] = mapped_column(Integer)
    sha256: Mapped[str] = mapped_column(String(64))
    details: Mapped[dict] = mapped_column(JSON, default=dict)
    asset_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utc_now)
