"""integrations: connections entered in the app (Jira, Teams)

Revision ID: 0025
Revises: 0024
"""
from alembic import op
import sqlalchemy as sa

revision = "0025"
down_revision = "0024"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table("integrations",
                    sa.Column("name", sa.Unicode(16), primary_key=True),
                    sa.Column("url", sa.Unicode(300), nullable=False),
                    sa.Column("project", sa.Unicode(32), nullable=False),
                    sa.Column("secret", sa.UnicodeText(), nullable=True))


def downgrade() -> None:
    op.drop_table("integrations")
