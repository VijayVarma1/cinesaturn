"""Per-shot image generation settings: the image model and quality profile chosen for each storyboard shot.

Additive only: one new table. Existing images keep their own generation record (model, checkpoint, settings) in
assets.generation; nothing is rewritten. A shot without a row uses the default image model.

Revision ID: 0016_shot_image_settings
Revises: 0015_concept_versions
"""
from alembic import op
import sqlalchemy as sa

revision = "0016_shot_image_settings"
down_revision = "0015_concept_versions"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "shot_image_settings",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("project_id", sa.Integer, sa.ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("shot_id", sa.String(40), nullable=False),
        sa.Column("model_key", sa.String(300), nullable=True),
        sa.Column("quality_profile", sa.String(32), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("project_id", "shot_id", name="uq_shot_image_settings"),
    )


def downgrade() -> None:
    op.drop_table("shot_image_settings")
