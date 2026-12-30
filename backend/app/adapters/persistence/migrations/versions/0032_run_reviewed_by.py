"""runs.reviewed_by: yedek seçiciyle geçen koşumu kontrol eden kişi

Revision ID: 0032
Revises: 0031
"""
from alembic import op
import sqlalchemy as sa

from app.adapters.persistence.db import Label

revision = "0032"
down_revision = "0031"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("runs", sa.Column("reviewed_by", Label(64), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("runs") as batch:
        batch.drop_column("reviewed_by")
