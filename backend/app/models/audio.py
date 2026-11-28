from datetime import datetime

from sqlalchemy import JSON, Boolean, Float, ForeignKey, Integer, String, UniqueConstraint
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
    # Phase 11 rework (migration 0012): the character this voice speaks for and what the voice is
    identity_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    presentation: Mapped[str | None] = mapped_column(String(16), nullable=True)   # of the character
    language: Mapped[str | None] = mapped_column(String(32), nullable=True)
    accent: Mapped[str | None] = mapped_column(String(64), nullable=True)
    style: Mapped[str | None] = mapped_column(String(200), nullable=True)       # speaking characteristics
    voice_gender: Mapped[str | None] = mapped_column(String(16), nullable=True)  # of the engine voice
    source: Mapped[str | None] = mapped_column(String(8), nullable=True)        # auto | user
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utc_now, onupdate=utc_now)


class DialogueAssignment(Base):
    """Which shot shows the speaker of one screenplay line (lip sync), or that the line is voice-over (Phase 11)."""

    __tablename__ = "dialogue_assignments"
    __table_args__ = (UniqueConstraint("storyboard_id", "line_key", name="uq_dialogue_line"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(Integer, ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    storyboard_id: Mapped[int] = mapped_column(Integer, ForeignKey("storyboards.id", ondelete="CASCADE"), index=True)
    line_key: Mapped[str] = mapped_column(String(40))
    shot_id: Mapped[str | None] = mapped_column(String(40), nullable=True)
    mode: Mapped[str] = mapped_column(String(16))            # lipsync | voice_over
    source: Mapped[str] = mapped_column(String(8))           # auto | user
    note: Mapped[str | None] = mapped_column(String(500), nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utc_now)
    updated_at: Mapped[datetime | None] = mapped_column(UTCDateTime, default=utc_now, onupdate=utc_now, nullable=True)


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
