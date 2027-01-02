"""llm_settings.full_page: "Devamını üret" sayfanın tüm metnini göndersin mi (varsayılan kapalı)

Revision ID: 0040
Revises: 0039
"""
from alembic import op
import sqlalchemy as sa

revision = "0040"
down_revision = "0039"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("llm_settings", sa.Column("full_page", sa.Boolean(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("llm_settings") as batch:
        batch.drop_column("full_page")
