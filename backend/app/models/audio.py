from datetime import datetime

from sqlalchemy import JSON, Boolean, Float, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.core.types import UTCDateTime
from app.models.project import utc_now


class VoiceProfile(Base):
    """The voice for one speaker in a project (NARRATOR or a character). Keeps voices consistent across scenes."""

    __tablename__ = "voice_profiles"

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(Integer, ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    speaker: Mapped[str] = mapped_column(String(80))
    model_id: Mapped[str] = mapped_column(String(64))      # AI registry model with speech_synthesis capability
    voice: Mapped[str] = mapped_column(String(200), default="")
    speed: Mapped[float] = mapped_column(Float, default=1.0)
    pitch: Mapped[float] = mapped_column(Float, default=0.0)  # semitones; applied only where the engine supports it
    volume: Mapped[float] = mapped_column(Float, default=1.0)
    locked: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utc_now, onupdate=utc_now)


class AudioMix(Base):
    """A versioned audio mix laid against a timeline: tracks, clips, ducking and subtitles."""

    __tablename__ = "audio_mixes"

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(Integer, ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    version: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(16), default="draft")  # draft | approved | superseded
    timeline_id: Mapped[int] = mapped_column(Integer)
    parent_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    source: Mapped[str] = mapped_column(String(16), default="generated")
    note: Mapped[str] = mapped_column(String(1000), default="")
    content: Mapped[dict] = mapped_column(JSON, default=dict)
    approval: Mapped[dict] = mapped_column(JSON, default=dict)
    render: Mapped[dict] = mapped_column(JSON, default=dict)   # last rendered WAV + QA report
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utc_now)
    approved_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
