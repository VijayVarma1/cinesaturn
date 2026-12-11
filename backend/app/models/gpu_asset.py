from datetime import datetime

from sqlalchemy import JSON, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.core.types import UTCDateTime
from app.models.project import utc_now

# GPU states
GPU_IDLE = "idle"
GPU_TEXT = "text"            # Ollama owns the GPU
GPU_IMAGE = "image"          # ComfyUI owns the GPU
GPU_VOICE = "voice"          # the Voice Studio worker owns the GPU
GPU_RELEASING = "releasing"
GPU_RECOVERY = "recovery_required"


class GpuState(Base):
    """Single-row record of who owns the GPU. A hint only: always reconciled against live readings."""

    __tablename__ = "gpu_state"

    id: Mapped[int] = mapped_column(primary_key=True)  # always 1
    state: Mapped[str] = mapped_column(String(24), default=GPU_IDLE)
    detail: Mapped[str] = mapped_column(Text, default="")
    evidence: Mapped[dict] = mapped_column(JSON, default=dict)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utc_now, onupdate=utc_now)


class Asset(Base):
    """A generated or uploaded media file and the exact specification that produced it."""

    __tablename__ = "assets"

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(Integer, ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(16))  # image | video | audio | document
    status: Mapped[str] = mapped_column(String(16), default="candidate")  # candidate | approved | rejected
    storyboard_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    shot_id: Mapped[str | None] = mapped_column(String(40), nullable=True, index=True)
    variant: Mapped[int] = mapped_column(Integer, default=0)
    relative_path: Mapped[str] = mapped_column(String(400))
    sha256: Mapped[str] = mapped_column(String(64))
    width: Mapped[int | None] = mapped_column(Integer, nullable=True)
    height: Mapped[int | None] = mapped_column(Integer, nullable=True)
    job_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    spec: Mapped[dict] = mapped_column(JSON, default=dict)        # frozen image_spec used
    generation: Mapped[dict] = mapped_column(JSON, default=dict)  # provider, model, sampler, timings
    review_note: Mapped[str] = mapped_column(String(1000), default="")
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utc_now)
    reviewed_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)


class ShotImageSetting(Base):
    """The image model and quality profile chosen for one storyboard shot (0016). No row = studio defaults."""

    __tablename__ = "shot_image_settings"
    __table_args__ = (UniqueConstraint("project_id", "shot_id", name="uq_shot_image_settings"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(Integer, ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    shot_id: Mapped[str] = mapped_column(String(40))
    model_key: Mapped[str | None] = mapped_column(String(300), nullable=True)
    quality_profile: Mapped[str | None] = mapped_column(String(32), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utc_now, onupdate=utc_now)
