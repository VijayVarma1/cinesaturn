from datetime import datetime, timezone

from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.core.types import UTCDateTime


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class Project(Base):
    __tablename__ = "projects"

    # --- v0.2 columns (unchanged) ---
    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    title: Mapped[str] = mapped_column(String(200))
    genre: Mapped[str] = mapped_column(String(100), default="Other")
    description: Mapped[str] = mapped_column(String(2000), default="")
    status: Mapped[str] = mapped_column(String(50), default="Draft")
    created_at: Mapped[datetime] = mapped_column(
        UTCDateTime, default=utc_now
    )

    # --- Sprint 1 (migration 0002) ---
    workflow_id: Mapped[str] = mapped_column(
        String(64), default="ai_filmmaking", server_default="ai_filmmaking", index=True
    )
    updated_at: Mapped[datetime | None] = mapped_column(
        UTCDateTime, default=utc_now, onupdate=utc_now, nullable=True
    )
    archived_at: Mapped[datetime | None] = mapped_column(
        UTCDateTime, nullable=True
    )
    # Set while the project is in Trash (Storage Manager); its rows stay so a restore is exact.
    deleted_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)

    stages: Mapped[list["ProjectStage"]] = relationship(  # noqa: F821
        back_populates="project",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="ProjectStage.sequence",
    )
