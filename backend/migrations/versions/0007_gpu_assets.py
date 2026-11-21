"""Sprint 5: persisted GPU ownership state and the asset library. Additive only.

Revision ID: 0007_gpu_assets
Revises: 0006_storyboards
"""
from alembic import op
import sqlalchemy as sa

revision = "0007_gpu_assets"
down_revision = "0006_storyboards"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "gpu_state",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("state", sa.String(24), nullable=False, server_default="idle"),
        sa.Column("detail", sa.Text(), nullable=False, server_default=""),
        sa.Column("evidence", sa.JSON(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "assets",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("project_id", sa.Integer(), sa.ForeignKey("projects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("status", sa.String(16), nullable=False, server_default="candidate"),
        sa.Column("storyboard_id", sa.Integer(), nullable=True),
        sa.Column("shot_id", sa.String(40), nullable=True),
        sa.Column("variant", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("relative_path", sa.String(400), nullable=False),
        sa.Column("sha256", sa.String(64), nullable=False),
        sa.Column("width", sa.Integer(), nullable=True),
        sa.Column("height", sa.Integer(), nullable=True),
        sa.Column("job_id", sa.String(36), nullable=True),
        sa.Column("spec", sa.JSON(), nullable=False),
        sa.Column("generation", sa.JSON(), nullable=False),
        sa.Column("review_note", sa.String(1000), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_assets_project_id", "assets", ["project_id"])
    op.create_index("ix_assets_storyboard_id", "assets", ["storyboard_id"])
    op.create_index("ix_assets_shot_id", "assets", ["shot_id"])


def downgrade() -> None:
    op.drop_table("assets")
    op.drop_table("gpu_state")
