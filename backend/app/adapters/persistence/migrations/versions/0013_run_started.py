"""when a run actually started (duration must not include queue time)

Revision ID: 0013
Revises: 0012
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import mssql, mysql, oracle

revision = "0013"
down_revision = "0012"
branch_labels = None
depends_on = None

Timestamp = (sa.DateTime().with_variant(mssql.DATETIME2(), "mssql")
             .with_variant(mysql.DATETIME(fsp=6), "mysql", "mariadb")
             .with_variant(oracle.TIMESTAMP(), "oracle"))


def upgrade() -> None:
    with op.batch_alter_table("runs") as batch:
        batch.add_column(sa.Column("started_at", Timestamp, nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("runs") as batch:
        batch.drop_column("started_at")
