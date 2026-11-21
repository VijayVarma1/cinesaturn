"""Phase 3: voice profiles and versioned audio mixes. Additive only (audio files are assets with kind='audio').

Revision ID: 0009_audio
Revises: 0008_timelines_renders
"""
from alembic import op
import sqlalchemy as sa

revision = "0009_audio"
down_revision = "0008_timelines_renders"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "voice_profiles",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("project_id", sa.Integer(), sa.ForeignKey("projects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("speaker", sa.String(80), nullable=False),
        sa.Column("model_id", sa.String(64), nullable=False),
        sa.Column("voice", sa.String(200), nullable=False, server_default=""),
        sa.Column("speed", sa.Float(), nullable=False, server_default="1.0"),
        sa.Column("pitch", sa.Float(), nullable=False, server_default="0"),
        sa.Column("volume", sa.Float(), nullable=False, server_default="1.0"),
        sa.Column("locked", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("project_id", "speaker", name="uq_voice_profiles_project_speaker"),
    )
    op.create_index("ix_voice_profiles_project_id", "voice_profiles", ["project_id"])
    op.create_table(
        "audio_mixes",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("project_id", sa.Integer(), sa.ForeignKey("projects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(16), nullable=False, server_default="draft"),
        sa.Column("timeline_id", sa.Integer(), nullable=False),
        sa.Column("parent_id", sa.Integer(), nullable=True),
        sa.Column("source", sa.String(16), nullable=False, server_default="generated"),
        sa.Column("note", sa.String(1000), nullable=False, server_default=""),
        sa.Column("content", sa.JSON(), nullable=False),
        sa.Column("approval", sa.JSON(), nullable=False),
        sa.Column("render", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_audio_mixes_project_id", "audio_mixes", ["project_id"])


def downgrade() -> None:
    op.drop_table("audio_mixes")
    op.drop_table("voice_profiles")
