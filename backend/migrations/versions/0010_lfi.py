"""Phase 6: LFI evidence register, discrepancies, versioned intelligence/narratives; document fingerprints and
page text. Additive only.

Revision ID: 0010_lfi
Revises: 0009_audio
"""
from alembic import op
import sqlalchemy as sa

revision = "0010_lfi"
down_revision = "0009_audio"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("project_documents") as batch:
        batch.add_column(sa.Column("sha256", sa.String(64), nullable=True))
        batch.add_column(sa.Column("doc_version", sa.Integer(), nullable=False, server_default="1"))
        batch.add_column(sa.Column("superseded_by", sa.String(36), nullable=True))
        batch.add_column(sa.Column("extraction", sa.JSON(), nullable=True))   # pages, OCR pages, page basis, errors
    op.create_table(
        "lfi_evidence",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("project_id", sa.Integer(), sa.ForeignKey("projects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("evidence_id", sa.String(24), nullable=False),
        sa.Column("document_id", sa.String(36), nullable=True),
        sa.Column("page", sa.Integer(), nullable=True),
        sa.Column("locator", sa.String(120), nullable=False, server_default=""),
        sa.Column("excerpt", sa.Text(), nullable=False, server_default=""),
        sa.Column("statement", sa.Text(), nullable=False),
        sa.Column("evidence_type", sa.String(24), nullable=False),
        sa.Column("category", sa.String(32), nullable=False),
        sa.Column("origin", sa.String(16), nullable=False, server_default="report"),
        sa.Column("status", sa.String(16), nullable=False, server_default="UNVERIFIED"),
        sa.Column("confidence", sa.Float(), nullable=True),
        sa.Column("reviewer_comment", sa.Text(), nullable=False, server_default=""),
        sa.Column("attributes", sa.JSON(), nullable=False),
        sa.Column("superseded", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("extraction_version", sa.String(16), nullable=False, server_default=""),
        sa.Column("history", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("project_id", "evidence_id", name="uq_lfi_evidence_project_id"),
    )
    op.create_index("ix_lfi_evidence_project_id", "lfi_evidence", ["project_id"])
    op.create_table(
        "lfi_discrepancies",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("project_id", sa.Integer(), sa.ForeignKey("projects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("fingerprint", sa.String(40), nullable=False),
        sa.Column("kind", sa.String(40), nullable=False),
        sa.Column("severity", sa.String(16), nullable=False, server_default="review"),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("evidence_ids", sa.JSON(), nullable=False),
        sa.Column("details", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(16), nullable=False, server_default="open"),
        sa.Column("resolution", sa.Text(), nullable=False, server_default=""),
        sa.Column("detected_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("still_detected", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.UniqueConstraint("project_id", "fingerprint", name="uq_lfi_discrepancy_fingerprint"),
    )
    op.create_index("ix_lfi_discrepancies_project_id", "lfi_discrepancies", ["project_id"])
    op.create_table(
        "lfi_outputs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("project_id", sa.Integer(), sa.ForeignKey("projects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(16), nullable=False, server_default="draft"),
        sa.Column("based_on_id", sa.Integer(), nullable=True),
        sa.Column("source", sa.String(16), nullable=False, server_default="generated"),
        sa.Column("snapshot", sa.String(64), nullable=False, server_default=""),
        sa.Column("job_id", sa.String(36), nullable=True),
        sa.Column("content", sa.JSON(), nullable=False),
        sa.Column("approval", sa.JSON(), nullable=False),
        sa.Column("note", sa.String(1000), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_lfi_outputs_project_id", "lfi_outputs", ["project_id"])


def downgrade() -> None:
    op.drop_table("lfi_outputs")
    op.drop_table("lfi_discrepancies")
    op.drop_table("lfi_evidence")
    with op.batch_alter_table("project_documents") as batch:
        for column in ("extraction", "superseded_by", "doc_version", "sha256"):
            batch.drop_column(column)
