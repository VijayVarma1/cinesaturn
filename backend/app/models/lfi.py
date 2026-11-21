from datetime import datetime

from sqlalchemy import JSON, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.core.types import UTCDateTime
from app.models.project import utc_now


class EvidenceItem(Base):
    """One traceable statement from an investigation document. Never verified automatically."""

    __tablename__ = "lfi_evidence"
    __table_args__ = (UniqueConstraint("project_id", "evidence_id", name="uq_lfi_evidence_project_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(Integer, ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    evidence_id: Mapped[str] = mapped_column(String(24))
    document_id: Mapped[str | None] = mapped_column(String(36), nullable=True)   # ProjectDocument.document_id
    page: Mapped[int | None] = mapped_column(Integer, nullable=True)
    locator: Mapped[str] = mapped_column(String(120), default="")
    excerpt: Mapped[str] = mapped_column(Text, default="")        # exact source wording
    statement: Mapped[str] = mapped_column(Text)                  # extracted / reviewer-edited statement
    evidence_type: Mapped[str] = mapped_column(String(24))        # FACT, OBSERVATION, INTERVIEW, ANALYSIS, ...
    category: Mapped[str] = mapped_column(String(32))             # identity, chronology, root_cause, ...
    origin: Mapped[str] = mapped_column(String(16), default="report")   # report | ai | reviewer
    status: Mapped[str] = mapped_column(String(16), default="UNVERIFIED")  # UNVERIFIED | VERIFIED | REJECTED
    confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    reviewer_comment: Mapped[str] = mapped_column(Text, default="")
    attributes: Mapped[dict] = mapped_column(JSON, default=dict)  # e.g. event date/time, RCA code
    superseded: Mapped[bool] = mapped_column(default=False)       # its document was replaced by a newer version
    extraction_version: Mapped[str] = mapped_column(String(16), default="")
    history: Mapped[list] = mapped_column(JSON, default=list)     # audit trail
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utc_now, onupdate=utc_now)


class Discrepancy(Base):
    __tablename__ = "lfi_discrepancies"
    __table_args__ = (UniqueConstraint("project_id", "fingerprint", name="uq_lfi_discrepancy_fingerprint"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(Integer, ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    fingerprint: Mapped[str] = mapped_column(String(40))
    kind: Mapped[str] = mapped_column(String(40))
    severity: Mapped[str] = mapped_column(String(16), default="review")   # blocking | review
    description: Mapped[str] = mapped_column(Text)
    evidence_ids: Mapped[list] = mapped_column(JSON, default=list)
    details: Mapped[dict] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(String(16), default="open")       # open | resolved | dismissed
    resolution: Mapped[str] = mapped_column(Text, default="")
    detected_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utc_now)
    resolved_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    still_detected: Mapped[bool] = mapped_column(default=True)


class LfiOutput(Base):
    """Versioned incident-intelligence records and learning narratives."""

    __tablename__ = "lfi_outputs"

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(Integer, ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(16))          # intelligence | narrative
    version: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(16), default="draft")   # draft | approved | superseded
    based_on_id: Mapped[int | None] = mapped_column(Integer, nullable=True)   # narrative -> intelligence record
    source: Mapped[str] = mapped_column(String(16), default="generated")      # generated | edit | ai
    snapshot: Mapped[str] = mapped_column(String(64), default="")     # hash of documents + evidence it rests on
    job_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    content: Mapped[dict] = mapped_column(JSON, default=dict)
    approval: Mapped[dict] = mapped_column(JSON, default=dict)
    note: Mapped[str] = mapped_column(String(1000), default="")
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utc_now)
    approved_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
