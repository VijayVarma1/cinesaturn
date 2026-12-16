"""Trash and storage management.

Additive only: a new `trash_items` table and a nullable `projects.deleted_at` column (a project in Trash keeps its
rows so it can be restored with every relationship). No existing row is changed.

Revision ID: 0018_trash
Revises: 0017_design_studio
"""
from alembic import op
import sqlalchemy as sa

revision = "0018_trash"
down_revision = "0017_design_studio"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "trash_items",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("kind", sa.String(24), nullable=False),
        sa.Column("ref_id", sa.String(64), nullable=False),
        sa.Column("label", sa.String(300), nullable=False),
        sa.Column("item_type", sa.String(40), nullable=False),
        sa.Column("project_id", sa.Integer, nullable=True, index=True),
        sa.Column("project_title", sa.String(200), nullable=False),
        sa.Column("location", sa.String(200), nullable=False),
        sa.Column("size_bytes", sa.Integer, nullable=False),
        sa.Column("status", sa.String(16), nullable=False, index=True),
        sa.Column("rows", sa.JSON, nullable=False),
        sa.Column("files", sa.JSON, nullable=False),
        sa.Column("note", sa.String(1000), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
    )
    with op.batch_alter_table("projects") as batch:
        batch.add_column(sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("projects") as batch:
        batch.drop_column("deleted_at")
    op.drop_table("trash_items")
