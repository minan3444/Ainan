"""flaky test quarantine

Revision ID: 0018
Revises: 0017
"""
from alembic import op
import sqlalchemy as sa

revision = "0018"
down_revision = "0017"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("tests") as batch:
        batch.add_column(sa.Column("quarantine_until", sa.Unicode(10), nullable=True))
        batch.add_column(sa.Column("quarantine_reason", sa.Unicode(200), nullable=True))
    with op.batch_alter_table("runs") as batch:
        batch.add_column(sa.Column("quarantined", sa.Boolean(), server_default=sa.false(), nullable=False))


def downgrade() -> None:
    with op.batch_alter_table("runs") as batch:
        batch.drop_column("quarantined")
    with op.batch_alter_table("tests") as batch:
        batch.drop_column("quarantine_reason")
        batch.drop_column("quarantine_until")
