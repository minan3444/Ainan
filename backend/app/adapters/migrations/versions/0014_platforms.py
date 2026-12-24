"""run platform and the platforms an agent offers

Revision ID: 0014
Revises: 0013
"""
from alembic import op
import sqlalchemy as sa

revision = "0014"
down_revision = "0013"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("runs") as batch:
        batch.add_column(sa.Column("platform", sa.Unicode(10), server_default="web", nullable=False))
    with op.batch_alter_table("agents") as batch:
        batch.add_column(sa.Column("platforms", sa.Unicode(50), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("agents") as batch:
        batch.drop_column("platforms")
    with op.batch_alter_table("runs") as batch:
        batch.drop_column("platform")
