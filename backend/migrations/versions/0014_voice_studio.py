"""Voice Studio (0.20.0): authorised speaker profiles, consent, recordings, prepared references, versions,
generated speech and an audit trail. Additive only: new tables, nothing existing is changed.

Revision ID: 0014_voice_studio
Revises: 0013_document_search
"""
from alembic import op
import sqlalchemy as sa

revision = "0014_voice_studio"
down_revision = "0013_document_search"
branch_labels = None
depends_on = None

TS = sa.DateTime(timezone=True)


def _profile_fk():
    return sa.ForeignKey("voice_studio_profiles.id", ondelete="CASCADE")


def upgrade() -> None:
    op.create_table(
        "voice_studio_profiles",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("speaker_name", sa.String(120), nullable=False),
        sa.Column("description", sa.Text, nullable=False, server_default=""),
        sa.Column("default_language", sa.String(16), nullable=False, server_default="en"),
        sa.Column("status", sa.String(16), nullable=False, server_default="draft"),
        sa.Column("version", sa.Integer, nullable=False, server_default="1"),
        sa.Column("folder", sa.String(200), nullable=False),
        sa.Column("last_backup_at", TS, nullable=True),
        sa.Column("created_at", TS, nullable=False),
        sa.Column("updated_at", TS, nullable=False),
    )
    op.create_table(
        "voice_studio_consents",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("profile_id", sa.Integer, _profile_fk(), nullable=False, index=True),
        sa.Column("speaker_name", sa.String(120), nullable=False),
        sa.Column("relationship", sa.String(16), nullable=False),
        sa.Column("recorded_by", sa.String(120), nullable=False),
        sa.Column("statement", sa.Text, nullable=False),
        sa.Column("method", sa.String(32), nullable=False),
        sa.Column("scope", sa.JSON, nullable=False),
        sa.Column("evidence_path", sa.String(300), nullable=True),
        sa.Column("granted_at", TS, nullable=False),
        sa.Column("expires_at", TS, nullable=True),
        sa.Column("revoked_at", TS, nullable=True),
        sa.Column("revoked_reason", sa.String(500), nullable=False, server_default=""),
    )
    op.create_table(
        "voice_studio_recordings",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("profile_id", sa.Integer, _profile_fk(), nullable=False, index=True),
        sa.Column("original_name", sa.String(200), nullable=False),
        sa.Column("original_path", sa.String(300), nullable=False),
        sa.Column("original_sha256", sa.String(64), nullable=False),
        sa.Column("working_path", sa.String(300), nullable=True),
        sa.Column("language", sa.String(16), nullable=False),
        sa.Column("style", sa.String(40), nullable=False, server_default="neutral"),
        sa.Column("transcript", sa.Text, nullable=False, server_default=""),
        sa.Column("transcript_source", sa.String(16), nullable=False, server_default="user"),
        sa.Column("source", sa.String(16), nullable=False, server_default="upload"),
        sa.Column("prompt_id", sa.String(40), nullable=True),
        sa.Column("duration_s", sa.Float, nullable=False, server_default="0"),
        sa.Column("sample_rate", sa.Integer, nullable=False, server_default="0"),
        sa.Column("channels", sa.Integer, nullable=False, server_default="0"),
        sa.Column("checks", sa.JSON, nullable=False),
        sa.Column("status", sa.String(16), nullable=False, server_default="ok"),
        sa.Column("created_at", TS, nullable=False),
    )
    op.create_table(
        "voice_studio_references",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("profile_id", sa.Integer, _profile_fk(), nullable=False, index=True),
        sa.Column("recording_id", sa.Integer, nullable=True),
        sa.Column("language", sa.String(16), nullable=False),
        sa.Column("path", sa.String(300), nullable=False),
        sa.Column("sha256", sa.String(64), nullable=False),
        sa.Column("transcript", sa.Text, nullable=False),
        sa.Column("duration_s", sa.Float, nullable=False),
        sa.Column("profile_version", sa.Integer, nullable=False),
        sa.Column("active", sa.Boolean, nullable=False, server_default=sa.true()),
        sa.Column("created_at", TS, nullable=False),
    )
    op.create_table(
        "voice_studio_profile_versions",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("profile_id", sa.Integer, _profile_fk(), nullable=False, index=True),
        sa.Column("version", sa.Integer, nullable=False),
        sa.Column("reason", sa.String(300), nullable=False),
        sa.Column("snapshot", sa.JSON, nullable=False),
        sa.Column("created_at", TS, nullable=False),
    )
    op.create_table(
        "voice_studio_assets",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("project_id", sa.Integer, sa.ForeignKey("projects.id", ondelete="SET NULL"), nullable=True, index=True),
        sa.Column("profile_id", sa.Integer, sa.ForeignKey("voice_studio_profiles.id", ondelete="SET NULL"), nullable=True, index=True),
        sa.Column("profile_version", sa.Integer, nullable=False, server_default="0"),
        sa.Column("title", sa.String(200), nullable=False, server_default=""),
        sa.Column("text", sa.Text, nullable=False),
        sa.Column("language", sa.String(16), nullable=False),
        sa.Column("engine_id", sa.String(64), nullable=False),
        sa.Column("model_revision", sa.String(64), nullable=False, server_default=""),
        sa.Column("settings", sa.JSON, nullable=False),
        sa.Column("segments", sa.JSON, nullable=False),
        sa.Column("folder", sa.String(300), nullable=False, server_default=""),
        sa.Column("final_path", sa.String(300), nullable=True),
        sa.Column("duration_s", sa.Float, nullable=False, server_default="0"),
        sa.Column("checks", sa.JSON, nullable=False),
        sa.Column("status", sa.String(16), nullable=False, server_default="queued"),
        sa.Column("error", sa.String(1000), nullable=False, server_default=""),
        sa.Column("job_id", sa.String(36), nullable=True),
        sa.Column("project_asset_id", sa.Integer, nullable=True),
        sa.Column("created_at", TS, nullable=False),
        sa.Column("updated_at", TS, nullable=False),
    )
    op.create_table(
        "voice_studio_audit",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("at", TS, nullable=False, index=True),
        sa.Column("action", sa.String(40), nullable=False),
        sa.Column("profile_id", sa.Integer, nullable=True, index=True),
        sa.Column("detail", sa.JSON, nullable=False),
    )


def downgrade() -> None:
    for t in ("voice_studio_audit", "voice_studio_assets", "voice_studio_profile_versions", "voice_studio_references",
              "voice_studio_recordings", "voice_studio_consents", "voice_studio_profiles"):
        op.drop_table(t)
