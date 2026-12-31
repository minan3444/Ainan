"""runs.browser, plans.browser: istenen markalı tarayıcı (chrome, msedge); boş: ortam / makine ayarı

Revision ID: 0033
Revises: 0032
"""
from alembic import op
import sqlalchemy as sa

from app.adapters.persistence.db import Label

revision = "0033"
down_revision = "0032"
branch_labels = None
depends_on = None


def upgrade() -> None:
    for table in ("runs", "plans"):
        op.add_column(table, sa.Column("browser", Label(10), nullable=True))


def downgrade() -> None:
    for table in ("runs", "plans"):
        with op.batch_alter_table(table) as batch:
            batch.drop_column("browser")
