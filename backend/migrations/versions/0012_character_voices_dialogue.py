"""Phase 11 rework: character-linked voices and dialogue-to-shot assignments. Additive only.

voice_profiles gains the character it speaks for and what the voice is (presentation, language, accent, speaking
style, the engine voice's own gender) plus whether a person chose it (source = user) or the app matched it (auto).
dialogue_assignments records which shot shows the speaker of each screenplay line (or that the line is voice-over),
per storyboard. Existing rows keep NULL / default values, so finished projects are unchanged.

Revision ID: 0012_character_voices
Revises: 0011_spec_assembly
"""
from alembic import op
import sqlalchemy as sa

revision = "0012_character_voices"
down_revision = "0011_spec_assembly"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("voice_profiles") as batch:
        batch.add_column(sa.Column("identity_id", sa.Integer, nullable=True))
        batch.add_column(sa.Column("presentation", sa.String(16), nullable=True))
        batch.add_column(sa.Column("language", sa.String(32), nullable=True))
        batch.add_column(sa.Column("accent", sa.String(64), nullable=True))
        batch.add_column(sa.Column("style", sa.String(200), nullable=True))
        batch.add_column(sa.Column("voice_gender", sa.String(16), nullable=True))
        batch.add_column(sa.Column("source", sa.String(8), nullable=True))
    op.create_table(
        "dialogue_assignments",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("project_id", sa.Integer(), sa.ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("storyboard_id", sa.Integer(), sa.ForeignKey("storyboards.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("line_key", sa.String(40), nullable=False),
        sa.Column("shot_id", sa.String(40), nullable=True),
        sa.Column("mode", sa.String(16), nullable=False),          # lipsync | voice_over
        sa.Column("source", sa.String(8), nullable=False),         # auto | user
        sa.Column("note", sa.String(500), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("storyboard_id", "line_key", name="uq_dialogue_line"),
    )


def downgrade() -> None:
    op.drop_table("dialogue_assignments")
    with op.batch_alter_table("voice_profiles") as batch:
        for col in ("source", "voice_gender", "style", "accent", "language", "presentation", "identity_id"):
            batch.drop_column(col)
