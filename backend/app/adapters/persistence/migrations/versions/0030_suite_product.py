"""suites.product_id: ekran kuralının projesi (boş: tüm projeler)

Revision ID: 0030
Revises: 0029
"""
from alembic import op
import sqlalchemy as sa

revision = "0030"
down_revision = "0029"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("suites", sa.Column("product_id", sa.Integer(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("suites") as batch:
        batch.drop_column("product_id")
