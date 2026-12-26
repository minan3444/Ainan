"""learned locators

Revision ID: 0007
Revises: 0006
"""
from alembic import op
import sqlalchemy as sa

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "locators",
        sa.Column("test_id", sa.Integer(), autoincrement=False, nullable=False),
        sa.Column("step_key", sa.Unicode(64), nullable=False),
        sa.Column("saved", sa.UnicodeText(), nullable=False),
        sa.ForeignKeyConstraint(["test_id"], ["tests.id"]),
        sa.PrimaryKeyConstraint("test_id", "step_key"))
    with op.batch_alter_table("run_steps") as batch:
        batch.add_column(sa.Column("healed", sa.UnicodeText(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("run_steps") as batch:
        batch.drop_column("healed")
    op.drop_table("locators")
