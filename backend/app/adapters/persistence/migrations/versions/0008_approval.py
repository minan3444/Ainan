"""test version approval

Revision ID: 0008
Revises: 0007
"""
from alembic import op
import sqlalchemy as sa

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("test_versions") as batch:
        batch.add_column(sa.Column("approved_by", sa.Unicode(64), nullable=True))
        batch.add_column(sa.Column("approved_source", sa.UnicodeText(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("test_versions") as batch:
        batch.drop_column("approved_source")
        batch.drop_column("approved_by")
