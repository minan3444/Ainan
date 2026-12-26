"""devices managed from the application

Revision ID: 0016
Revises: 0015
"""
from alembic import op
import sqlalchemy as sa

revision = "0016"
down_revision = "0015"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "devices",
        sa.Column("id", sa.Integer(), sa.Identity(), primary_key=True),
        sa.Column("name", sa.Unicode(100), nullable=False, unique=True),
        sa.Column("platform", sa.Unicode(10), nullable=False),
        sa.Column("server", sa.Unicode(300), nullable=False),
        sa.Column("capabilities", sa.UnicodeText(), nullable=False),
        sa.Column("screenshots", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("active", sa.Boolean(), server_default=sa.true(), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("devices")
