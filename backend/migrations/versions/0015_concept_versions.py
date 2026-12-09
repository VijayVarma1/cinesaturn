"""AI Director concept versions: edit, refine with AI, regenerate one concept, compare and approve one exact version.
Additive only: a new table and one nullable column. Existing concept sets keep their original content untouched;
each of their concepts is copied into the new table as version 1 (ai_generated), and a concept set that was already
approved records that version as the approved one, so existing projects and their production plans stay valid.

Revision ID: 0015_concept_versions
Revises: 0014_voice_studio
"""
from alembic import op
import sqlalchemy as sa

revision = "0015_concept_versions"
down_revision = "0014_voice_studio"
branch_labels = None
depends_on = None

TS = sa.DateTime(timezone=True)


def upgrade() -> None:
    op.create_table(
        "director_concept_versions",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("project_id", sa.Integer, sa.ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("output_id", sa.Integer, sa.ForeignKey("director_outputs.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("concept_id", sa.String(16), nullable=False),
        sa.Column("version", sa.Integer, nullable=False),
        sa.Column("source", sa.String(24), nullable=False),
        sa.Column("status", sa.String(16), nullable=False, server_default="saved"),
        sa.Column("content", sa.JSON, nullable=False),
        sa.Column("summary", sa.String(500), nullable=False, server_default=""),
        sa.Column("instruction", sa.String(2000), nullable=False, server_default=""),
        sa.Column("based_on_version_id", sa.Integer, nullable=True),
        sa.Column("job_id", sa.String(36), nullable=True),
        sa.Column("model_id", sa.String(64), nullable=True),
        sa.Column("created_at", TS, nullable=False),
        sa.Column("saved_at", TS, nullable=True),
        sa.Column("decided_at", TS, nullable=True),
        sa.Column("approved_at", TS, nullable=True),
        sa.UniqueConstraint("output_id", "concept_id", "version", name="uq_director_concept_version"),
    )
    with op.batch_alter_table("director_outputs") as batch:
        batch.add_column(sa.Column("selected_concept_version_id", sa.Integer, nullable=True))

    # Backfill: every existing concept becomes version 1. Timestamps are copied as stored (raw text), so their
    # format matches the rest of the database exactly.
    bind = op.get_bind()
    outputs = sa.table(
        "director_outputs",
        sa.column("id", sa.Integer), sa.column("project_id", sa.Integer), sa.column("kind", sa.String),
        sa.column("status", sa.String), sa.column("selected_concept_id", sa.String),
        sa.column("selected_concept_version_id", sa.Integer), sa.column("content", sa.JSON),
        sa.column("job_id", sa.String), sa.column("model_id", sa.String),
        sa.column("created_at", sa.String), sa.column("approved_at", sa.String),
    )
    versions = sa.table(
        "director_concept_versions",
        sa.column("id", sa.Integer), sa.column("project_id", sa.Integer), sa.column("output_id", sa.Integer),
        sa.column("concept_id", sa.String), sa.column("version", sa.Integer), sa.column("source", sa.String),
        sa.column("status", sa.String), sa.column("content", sa.JSON), sa.column("summary", sa.String),
        sa.column("instruction", sa.String), sa.column("job_id", sa.String), sa.column("model_id", sa.String),
        sa.column("created_at", sa.String), sa.column("saved_at", sa.String), sa.column("approved_at", sa.String),
    )
    rows = bind.execute(sa.select(outputs).where(outputs.c.kind == "concepts")).mappings().all()
    for row in rows:
        content = row["content"] or {}
        for concept in content.get("concepts", []):
            cid = concept.get("id")
            if not cid:
                continue
            body = {k: v for k, v in concept.items() if k != "id"}
            approved = row["status"] == "approved" and row["selected_concept_id"] == cid
            result = bind.execute(versions.insert().values(
                project_id=row["project_id"], output_id=row["id"], concept_id=cid, version=1,
                source="ai_generated", status="saved", content=body, summary="Original AI generation",
                instruction="", job_id=row["job_id"], model_id=row["model_id"],
                created_at=row["created_at"], saved_at=row["created_at"],
                approved_at=row["approved_at"] if approved else None,
            ))
            if approved:
                bind.execute(outputs.update().where(outputs.c.id == row["id"]).values(
                    selected_concept_version_id=result.lastrowid))


def downgrade() -> None:
    with op.batch_alter_table("director_outputs") as batch:
        batch.drop_column("selected_concept_version_id")
    op.drop_table("director_concept_versions")
