"""failure evidence, automatic retry count, batch notification time

Revision ID: 0015
Revises: 0014
"""
from alembic import op
import sqlalchemy as sa

from app.adapters.persistence.db import Timestamp

revision = "0015"
down_revision = "0014"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("run_steps") as batch:
        batch.add_column(sa.Column("evidence", sa.UnicodeText(), nullable=True))
    with op.batch_alter_table("runs") as batch:
        batch.add_column(sa.Column("tries", sa.Integer(), server_default="1", nullable=False))
    with op.batch_alter_table("batches") as batch:
        batch.add_column(sa.Column("notified_at", Timestamp, nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("batches") as batch:
        batch.drop_column("notified_at")
    with op.batch_alter_table("runs") as batch:
        batch.drop_column("tries")
    with op.batch_alter_table("run_steps") as batch:
        batch.drop_column("evidence")
