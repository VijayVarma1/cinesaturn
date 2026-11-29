"""Phase 11.8: search across a project's documents. Additive only.

document_chunks holds each document's text in passages (page number kept for citations) and, when a local
embedding model is configured, each passage's embedding. On SQLite an FTS5 index (document_chunks_fts) gives
keyword search with BM25 ranking; triggers keep it in step. Existing documents are indexed on first search.

Revision ID: 0013_document_search
Revises: 0012_character_voices
"""
from alembic import op
import sqlalchemy as sa

revision = "0013_document_search"
down_revision = "0012_character_voices"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "document_chunks",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("project_id", sa.Integer(), sa.ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("document_id", sa.String(36), nullable=False, index=True),
        sa.Column("page", sa.Integer, nullable=True),
        sa.Column("chunk", sa.Integer, nullable=False),
        sa.Column("text", sa.Text, nullable=False),
        sa.Column("embedding", sa.JSON, nullable=True),
        sa.Column("embed_model", sa.String(64), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    if op.get_bind().dialect.name == "sqlite":
        op.execute("CREATE VIRTUAL TABLE document_chunks_fts USING fts5(text, content='document_chunks', "
                   "content_rowid='id', tokenize='porter unicode61')")
        op.execute("CREATE TRIGGER document_chunks_ai AFTER INSERT ON document_chunks BEGIN "
                   "INSERT INTO document_chunks_fts(rowid, text) VALUES (new.id, new.text); END")
        op.execute("CREATE TRIGGER document_chunks_ad AFTER DELETE ON document_chunks BEGIN "
                   "INSERT INTO document_chunks_fts(document_chunks_fts, rowid, text) VALUES('delete', old.id, old.text); END")
        op.execute("CREATE TRIGGER document_chunks_au AFTER UPDATE OF text ON document_chunks BEGIN "
                   "INSERT INTO document_chunks_fts(document_chunks_fts, rowid, text) VALUES('delete', old.id, old.text); "
                   "INSERT INTO document_chunks_fts(rowid, text) VALUES (new.id, new.text); END")


def downgrade() -> None:
    if op.get_bind().dialect.name == "sqlite":
        for name in ("document_chunks_ai", "document_chunks_ad", "document_chunks_au"):
            op.execute(f"DROP TRIGGER IF EXISTS {name}")
        op.execute("DROP TABLE IF EXISTS document_chunks_fts")
    op.drop_table("document_chunks")
