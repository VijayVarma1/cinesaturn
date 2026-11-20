"""Sprint 1: project-to-workflow association and production stages.

Additive only:
- projects.workflow_id  (existing rows -> 'ai_filmmaking')
- projects.updated_at   (existing rows -> created_at)
- projects.archived_at
- new table project_stages

Revision ID: 0002_workflows
Revises: 0001_baseline
"""
from alembic import op
import sqlalchemy as sa

revision = "0002_workflows"
down_revision = "0001_baseline"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("projects") as batch:
        batch.add_column(
            sa.Column(
                "workflow_id",
                sa.String(64),
                nullable=False,
                server_default="ai_filmmaking",
            )
        )
        batch.add_column(sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True))
        batch.add_column(sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True))
        batch.create_index("ix_projects_workflow_id", ["workflow_id"])

    op.execute("UPDATE projects SET updated_at = created_at WHERE updated_at IS NULL")

    op.create_table(
        "project_stages",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "project_id",
            sa.Integer(),
            sa.ForeignKey("projects.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("stage_key", sa.String(64), nullable=False),
        sa.Column("sequence", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(32), nullable=False, server_default="not_started"),
        sa.Column("requires_approval", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("notes", sa.String(2000), nullable=False, server_default=""),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("project_id", "stage_key", name="uq_project_stage"),
    )
    op.create_index("ix_project_stages_project_id", "project_stages", ["project_id"])


def downgrade() -> None:
    op.drop_index("ix_project_stages_project_id", table_name="project_stages")
    op.drop_table("project_stages")
    with op.batch_alter_table("projects") as batch:
        batch.drop_index("ix_projects_workflow_id")
        batch.drop_column("archived_at")
        batch.drop_column("updated_at")
        batch.drop_column("workflow_id")
