"""Poster & Banner Studio: designs, versions, artworks and exports.

Additive only: four new tables. No existing table or row is changed.

Revision ID: 0017_design_studio
Revises: 0016_shot_image_settings
"""
from alembic import op
import sqlalchemy as sa

revision = "0017_design_studio"
down_revision = "0016_shot_image_settings"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "design_documents",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("category", sa.String(40), nullable=False),
        sa.Column("project_id", sa.Integer, sa.ForeignKey("projects.id", ondelete="SET NULL"), nullable=True, index=True),
        sa.Column("format_id", sa.String(40), nullable=True),
        sa.Column("quality", sa.String(16), nullable=False),
        sa.Column("style", sa.String(40), nullable=True),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("brief", sa.JSON, nullable=False),
        sa.Column("document", sa.JSON, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "design_versions",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("design_id", sa.Integer, sa.ForeignKey("design_documents.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("number", sa.Integer, nullable=False),
        sa.Column("label", sa.String(200), nullable=False),
        sa.Column("document", sa.JSON, nullable=False),
        sa.Column("brief", sa.JSON, nullable=False),
        sa.Column("digest", sa.String(64), nullable=False),
        sa.Column("preview_path", sa.String(400), nullable=True),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("review_note", sa.String(1000), nullable=False),
        sa.Column("qa", sa.JSON, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_table(
        "design_artworks",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("design_id", sa.Integer, sa.ForeignKey("design_documents.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("source", sa.String(16), nullable=False),
        sa.Column("prompt", sa.Text, nullable=False),
        sa.Column("negative_prompt", sa.Text, nullable=False),
        sa.Column("model_key", sa.String(300), nullable=True),
        sa.Column("quality_profile", sa.String(32), nullable=True),
        sa.Column("quality_level", sa.String(16), nullable=False),
        sa.Column("seed", sa.Integer, nullable=True),
        sa.Column("native_width", sa.Integer, nullable=True),
        sa.Column("native_height", sa.Integer, nullable=True),
        sa.Column("width", sa.Integer, nullable=True),
        sa.Column("height", sa.Integer, nullable=True),
        sa.Column("native_path", sa.String(400), nullable=True),
        sa.Column("relative_path", sa.String(400), nullable=True),
        sa.Column("sha256", sa.String(64), nullable=True),
        sa.Column("generation", sa.JSON, nullable=False),
        sa.Column("error", sa.String(1000), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_table(
        "design_exports",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("design_id", sa.Integer, sa.ForeignKey("design_documents.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("version_id", sa.Integer, nullable=True),
        sa.Column("format", sa.String(8), nullable=False),
        sa.Column("width", sa.Integer, nullable=False),
        sa.Column("height", sa.Integer, nullable=False),
        sa.Column("dpi", sa.Integer, nullable=True),
        sa.Column("relative_path", sa.String(400), nullable=False),
        sa.Column("bytes", sa.Integer, nullable=False),
        sa.Column("sha256", sa.String(64), nullable=False),
        sa.Column("details", sa.JSON, nullable=False),
        sa.Column("asset_id", sa.Integer, nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("design_exports")
    op.drop_table("design_artworks")
    op.drop_table("design_versions")
    op.drop_table("design_documents")
