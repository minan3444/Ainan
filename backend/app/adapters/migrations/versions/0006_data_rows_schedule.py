"""data rows and plan schedule

Revision ID: 0006
Revises: 0005
"""
from alembic import op
import sqlalchemy as sa

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("runs") as batch:
        batch.add_column(sa.Column("data_row", sa.Integer(), nullable=True))
    with op.batch_alter_table("plans") as batch:
        batch.add_column(sa.Column("run_time", sa.Unicode(5), nullable=True))
        batch.add_column(sa.Column("run_days", sa.Unicode(1000), server_default="[]", nullable=False))
        batch.add_column(sa.Column("last_scheduled", sa.Unicode(10), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("plans") as batch:
        for column in ("last_scheduled", "run_days", "run_time"):
            batch.drop_column(column)
    with op.batch_alter_table("runs") as batch:
        batch.drop_column("data_row")
