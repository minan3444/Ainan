"""requirement ids on tests

Revision ID: 0022
Revises: 0021
"""
from alembic import op
import sqlalchemy as sa

from app.adapters.persistence.db import JsonText

revision = "0022"
down_revision = "0021"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("tests") as batch:
        batch.add_column(sa.Column("requirements", JsonText(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("tests") as batch:
        batch.drop_column("requirements")
