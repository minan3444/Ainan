"""llm_settings.vision: adsız resim öğeleri görüntüden okunsun mu (varsayılan kapalı)

Revision ID: 0028
Revises: 0027
"""
from alembic import op
import sqlalchemy as sa

revision = "0028"
down_revision = "0027"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("llm_settings", sa.Column("vision", sa.Boolean(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("llm_settings") as batch:
        batch.drop_column("vision")
