"""Voice Studio (0.20.0): authorised speaker voices shared by every workflow. Audio files live in the voice data
folder (app.voice.storage); these tables hold metadata only. Names are prefixed voice_studio_ because
voice_profiles already exists (Audio Studio speaker voices per project)."""
from datetime import datetime

from sqlalchemy import JSON, Boolean, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.core.types import UTCDateTime
from app.models.project import utc_now


class VoiceStudioProfile(Base):
    __tablename__ = "voice_studio_profiles"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    speaker_name: Mapped[str] = mapped_column(String(120))          # shown wherever the voice is offered
    description: Mapped[str] = mapped_column(Text, default="")
    default_language: Mapped[str] = mapped_column(String(16), default="en")
    status: Mapped[str] = mapped_column(String(16), default="draft")  # draft | ready | archived
    version: Mapped[int] = mapped_column(Integer, default=1)          # bumps when recordings/references change
    folder: Mapped[str] = mapped_column(String(200))                  # relative to the voice data folder
    last_backup_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utc_now, onupdate=utc_now)


class VoiceStudioConsent(Base):
    """Who authorised what. A profile is usable only while an active consent covers the action and language."""

    __tablename__ = "voice_studio_consents"

    id: Mapped[int] = mapped_column(primary_key=True)
    profile_id: Mapped[int] = mapped_column(Integer, ForeignKey("voice_studio_profiles.id", ondelete="CASCADE"), index=True)
    speaker_name: Mapped[str] = mapped_column(String(120))
    relationship: Mapped[str] = mapped_column(String(16))             # self | authorised
    recorded_by: Mapped[str] = mapped_column(String(120))
    statement: Mapped[str] = mapped_column(Text)
    method: Mapped[str] = mapped_column(String(32))                   # typed_attestation | signed_document | recorded_statement
    scope: Mapped[dict] = mapped_column(JSON, default=dict)           # clone, generate, languages, uses
    evidence_path: Mapped[str | None] = mapped_column(String(300), nullable=True)
    granted_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utc_now)
    expires_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    revoked_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    revoked_reason: Mapped[str] = mapped_column(String(500), default="")


class VoiceStudioRecording(Base):
    __tablename__ = "voice_studio_recordings"

    id: Mapped[int] = mapped_column(primary_key=True)
    profile_id: Mapped[int] = mapped_column(Integer, ForeignKey("voice_studio_profiles.id", ondelete="CASCADE"), index=True)
    original_name: Mapped[str] = mapped_column(String(200))
    original_path: Mapped[str] = mapped_column(String(300))           # never modified
    original_sha256: Mapped[str] = mapped_column(String(64))
    working_path: Mapped[str | None] = mapped_column(String(300), nullable=True)  # mono 24 kHz PCM copy
    language: Mapped[str] = mapped_column(String(16))
    style: Mapped[str] = mapped_column(String(40), default="neutral")
    transcript: Mapped[str] = mapped_column(Text, default="")
    transcript_source: Mapped[str] = mapped_column(String(16), default="user")  # user | asr | script
    source: Mapped[str] = mapped_column(String(16), default="upload")           # upload | microphone | trainer
    prompt_id: Mapped[str | None] = mapped_column(String(40), nullable=True)
    duration_s: Mapped[float] = mapped_column(Float, default=0.0)
    sample_rate: Mapped[int] = mapped_column(Integer, default=0)
    channels: Mapped[int] = mapped_column(Integer, default=0)
    checks: Mapped[dict] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(String(16), default="ok")     # ok | warning | rejected
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utc_now)


class VoiceStudioReference(Base):
    """A prepared reference clip (conditioning input). Not a trained model."""

    __tablename__ = "voice_studio_references"

    id: Mapped[int] = mapped_column(primary_key=True)
    profile_id: Mapped[int] = mapped_column(Integer, ForeignKey("voice_studio_profiles.id", ondelete="CASCADE"), index=True)
    recording_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    language: Mapped[str] = mapped_column(String(16))
    path: Mapped[str] = mapped_column(String(300))
    sha256: Mapped[str] = mapped_column(String(64))
    transcript: Mapped[str] = mapped_column(Text)
    duration_s: Mapped[float] = mapped_column(Float)
    profile_version: Mapped[int] = mapped_column(Integer)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utc_now)


class VoiceStudioProfileVersion(Base):
    __tablename__ = "voice_studio_profile_versions"

    id: Mapped[int] = mapped_column(primary_key=True)
    profile_id: Mapped[int] = mapped_column(Integer, ForeignKey("voice_studio_profiles.id", ondelete="CASCADE"), index=True)
    version: Mapped[int] = mapped_column(Integer)
    reason: Mapped[str] = mapped_column(String(300))
    snapshot: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utc_now)


class VoiceStudioAsset(Base):
    """Generated speech: text, segments, the voice and engine that made it. The original stitched file is kept;
    exports and project copies are made from it, never over it."""

    __tablename__ = "voice_studio_assets"

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("projects.id", ondelete="SET NULL"), nullable=True, index=True)
    profile_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("voice_studio_profiles.id", ondelete="SET NULL"), nullable=True, index=True)
    profile_version: Mapped[int] = mapped_column(Integer, default=0)
    title: Mapped[str] = mapped_column(String(200), default="")
    text: Mapped[str] = mapped_column(Text)
    language: Mapped[str] = mapped_column(String(16))
    engine_id: Mapped[str] = mapped_column(String(64))
    model_revision: Mapped[str] = mapped_column(String(64), default="")
    settings: Mapped[dict] = mapped_column(JSON, default=dict)
    segments: Mapped[list] = mapped_column(JSON, default=list)
    folder: Mapped[str] = mapped_column(String(300), default="")
    final_path: Mapped[str | None] = mapped_column(String(300), nullable=True)
    duration_s: Mapped[float] = mapped_column(Float, default=0.0)
    checks: Mapped[dict] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(String(16), default="queued")  # queued | generating | ready | failed | cancelled
    error: Mapped[str] = mapped_column(String(1000), default="")
    job_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    project_asset_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utc_now, onupdate=utc_now)


class VoiceStudioAudit(Base):
    """Consent, clone, generate, export and delete events. Ids and counts only - no audio, no full text."""

    __tablename__ = "voice_studio_audit"

    id: Mapped[int] = mapped_column(primary_key=True)
    at: Mapped[datetime] = mapped_column(UTCDateTime, default=utc_now, index=True)
    action: Mapped[str] = mapped_column(String(40))
    profile_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    detail: Mapped[dict] = mapped_column(JSON, default=dict)
