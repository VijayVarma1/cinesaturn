"""Sprint 4: visual identities, storyboards, storyboard scenes. Additive only.

Revision ID: 0006_storyboards
Revises: 0005_screenplays
"""
from alembic import op
import sqlalchemy as sa

revision = "0006_storyboards"
down_revision = "0005_screenplays"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "visual_identities",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("project_id", sa.Integer(), sa.ForeignKey("projects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("name", sa.String(80), nullable=False),
        sa.Column("attributes", sa.JSON(), nullable=False),
        sa.Column("prompt_fragment", sa.String(600), nullable=False),
        sa.Column("reference_asset_ids", sa.JSON(), nullable=False),
        sa.Column("locked", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("source", sa.String(8), nullable=False, server_default="ai"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("project_id", "kind", "name", name="uq_identity_name"),
    )
    op.create_index("ix_visual_identities_project_id", "visual_identities", ["project_id"])

    op.create_table(
        "storyboards",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("project_id", sa.Integer(), sa.ForeignKey("projects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(16), nullable=False, server_default="draft"),
        sa.Column("generation_status", sa.String(16), nullable=False, server_default="generating"),
        sa.Column("screenplay_id", sa.Integer(), nullable=False),
        sa.Column("identity_versions", sa.JSON(), nullable=False),
        sa.Column("approval", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("project_id", "version", name="uq_storyboard_version"),
    )
    op.create_index("ix_storyboards_project_id", "storyboards", ["project_id"])

    op.create_table(
        "storyboard_scenes",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("storyboard_id", sa.Integer(), sa.ForeignKey("storyboards.id", ondelete="CASCADE"), nullable=False),
        sa.Column("number", sa.Integer(), nullable=False),
        sa.Column("source_scene", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(16), nullable=False, server_default="pending"),
        sa.Column("shots", sa.JSON(), nullable=True),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("job_id", sa.String(36), nullable=True),
        sa.Column("revision", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("history", sa.JSON(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("storyboard_id", "number", name="uq_storyboard_scene_number"),
    )
    op.create_index("ix_storyboard_scenes_storyboard_id", "storyboard_scenes", ["storyboard_id"])


def downgrade() -> None:
    op.drop_table("storyboard_scenes")
    op.drop_table("storyboards")
    op.drop_table("visual_identities")
