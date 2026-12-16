"""Trash (Recycle Bin): one row per deleted item, with everything needed to restore it or remove it for good."""

from datetime import datetime

from sqlalchemy import JSON, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.core.types import UTCDateTime
from app.models.project import utc_now


class TrashItem(Base):
    __tablename__ = "trash_items"

    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(String(24))                      # project | asset | render | timeline | design | design_export
    ref_id: Mapped[str] = mapped_column(String(64))                    # id of the original record
    label: Mapped[str] = mapped_column(String(300))
    item_type: Mapped[str] = mapped_column(String(40))                 # human-readable type, e.g. "Image"
    project_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    project_title: Mapped[str] = mapped_column(String(200), default="")
    location: Mapped[str] = mapped_column(String(200), default="")     # studio / place it came from
    size_bytes: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(16), default="trashed", index=True)  # trashed | restored | purged
    rows: Mapped[dict] = mapped_column(JSON, default=dict)             # database rows removed (for restore)
    files: Mapped[list] = mapped_column(JSON, default=list)            # [{original, trash, bytes, sha256}]
    note: Mapped[str] = mapped_column(String(1000), default="")
    deleted_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utc_now)
    finished_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)  # restored or purged
