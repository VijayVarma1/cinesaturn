"""Sprint 2 Track C: AI Director outputs; separate load/generation timing on jobs.

Additive only.

Revision ID: 0004_director
Revises: 0003_briefs_documents_jobs
"""
from alembic import op
import sqlalchemy as sa

revision = "0004_director"
down_revision = "0003_briefs_documents_jobs"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "director_outputs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("project_id", sa.Integer(), sa.ForeignKey("projects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("kind", sa.String(32), nullable=False),  # concepts | production_plan
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(16), nullable=False, server_default="draft"),
        sa.Column("brief_version", sa.Integer(), nullable=False),
        sa.Column("based_on_output_id", sa.Integer(), nullable=True),
        sa.Column("selected_concept_id", sa.String(16), nullable=True),
        sa.Column("job_id", sa.String(36), nullable=True),
        sa.Column("model_id", sa.String(64), nullable=True),
        sa.Column("direction", sa.String(2000), nullable=False, server_default=""),
        sa.Column("content", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("project_id", "kind", "version", name="uq_director_output_version"),
    )
    op.create_index("ix_director_outputs_project_id", "director_outputs", ["project_id"])

    with op.batch_alter_table("generation_jobs") as batch:
        batch.add_column(sa.Column("load_ms", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("generation_ms", sa.Integer(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("generation_jobs") as batch:
        batch.drop_column("generation_ms")
        batch.drop_column("load_ms")
    op.drop_table("director_outputs")
