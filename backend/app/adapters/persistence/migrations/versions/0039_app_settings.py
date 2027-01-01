"""app_settings: arayüzden değişen seçenekler (ilki: beni hatırla)

Revision ID: 0039
Revises: 0038
"""
from alembic import op
import sqlalchemy as sa

revision = "0039"
down_revision = "0038"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table("app_settings",
                    sa.Column("name", sa.Unicode(32), primary_key=True),
                    sa.Column("value", sa.Unicode(200), nullable=False))


def downgrade() -> None:
    op.drop_table("app_settings")
