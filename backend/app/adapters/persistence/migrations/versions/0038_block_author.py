"""blocks: en son kaydeden (çift onayda kendi bloğunu onaylayamaz)

Revision ID: 0038
Revises: 0037
"""
from alembic import op
import sqlalchemy as sa

revision = "0038"
down_revision = "0037"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("blocks") as batch:
        batch.add_column(sa.Column("updated_by", sa.Unicode(64), nullable=False, server_default=""))


def downgrade() -> None:
    with op.batch_alter_table("blocks") as batch:
        batch.drop_column("updated_by")
