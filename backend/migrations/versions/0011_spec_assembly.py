"""Phase 7.2: pin the image-spec assembly rules per storyboard. Additive only.

Image specs are assembled from a storyboard's shots when they are read. A NULL value means the rules in
force before Phase 7.2 (assembly 1.1/1.2), so existing storyboards keep exactly their prompts; storyboards
created from Phase 7.2 on store "1.3" (style-led prompts, characters named in the description attached).

Revision ID: 0011_spec_assembly
Revises: 0010_lfi
"""
from alembic import op
import sqlalchemy as sa

revision = "0011_spec_assembly"
down_revision = "0010_lfi"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("storyboards") as batch:
        batch.add_column(sa.Column("spec_assembly", sa.String(8), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("storyboards") as batch:
        batch.drop_column("spec_assembly")
