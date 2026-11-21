"""Sprint 3: screenplays and screenplay scenes.

Additive only.

Revision ID: 0005_screenplays
Revises: 0004_director
"""
from alembic import op
import sqlalchemy as sa

revision = "0005_screenplays"
down_revision = "0004_director"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "screenplays",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("project_id", sa.Integer(), sa.ForeignKey("projects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(16), nullable=False, server_default="draft"),
        sa.Column("generation_status", sa.String(16), nullable=False, server_default="generating"),
        sa.Column("brief_version", sa.Integer(), nullable=False),
        sa.Column("plan_output_id", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("approval", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("project_id", "version", name="uq_screenplay_version"),
    )
    op.create_index("ix_screenplays_project_id", "screenplays", ["project_id"])

    op.create_table(
        "screenplay_scenes",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("screenplay_id", sa.Integer(), sa.ForeignKey("screenplays.id", ondelete="CASCADE"), nullable=False),
        sa.Column("number", sa.Integer(), nullable=False),
        sa.Column("plan_scene", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(16), nullable=False, server_default="pending"),
        sa.Column("content", sa.JSON(), nullable=True),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("job_id", sa.String(36), nullable=True),
        sa.Column("revision", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("edited_by", sa.String(8), nullable=True),
        sa.Column("history", sa.JSON(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("screenplay_id", "number", name="uq_screenplay_scene_number"),
    )
    op.create_index("ix_screenplay_scenes_screenplay_id", "screenplay_scenes", ["screenplay_id"])


def downgrade() -> None:
    op.drop_table("screenplay_scenes")
    op.drop_table("screenplays")
