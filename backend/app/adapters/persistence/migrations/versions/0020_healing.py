"""healing proposals and ai decisions

Revision ID: 0020
Revises: 0019
"""
from alembic import op
import sqlalchemy as sa

from app.adapters.persistence.db import JsonText, Timestamp

revision = "0020"
down_revision = "0019"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("run_steps") as batch:
        batch.add_column(sa.Column("target", JsonText(), nullable=True))
        batch.add_column(sa.Column("page", sa.UnicodeText(), nullable=True))
    op.create_table(
        "healing_proposals",
        sa.Column("id", sa.Integer(), sa.Identity(), primary_key=True),
        sa.Column("project_id", sa.Integer(), sa.ForeignKey("projects.id"), nullable=False),
        sa.Column("run_id", sa.Unicode(32), sa.ForeignKey("runs.id"), nullable=False),
        sa.Column("step_number", sa.Integer(), nullable=False),
        sa.Column("test_id", sa.Integer(), sa.ForeignKey("tests.id"), nullable=False),
        sa.Column("action", sa.Unicode(32), nullable=False),
        sa.Column("old_target", JsonText(), nullable=False),
        sa.Column("new_target", JsonText(), nullable=False),
        sa.Column("confidence", sa.Integer(), nullable=False),
        sa.Column("reason", sa.Unicode(500), nullable=False),
        sa.Column("status", sa.Unicode(10), nullable=False),
        sa.Column("decided_by", sa.Unicode(64), nullable=True),
        sa.Column("decided_at", Timestamp, nullable=True),
        sa.Column("created_at", Timestamp, nullable=False),
    )
    op.create_table(
        "ai_decisions",
        sa.Column("id", sa.Integer(), sa.Identity(), primary_key=True),
        sa.Column("at", Timestamp, nullable=False),
        sa.Column("actor", sa.Unicode(64), nullable=False),
        sa.Column("kind", sa.Unicode(16), nullable=False),
        sa.Column("model", sa.Unicode(100), nullable=False),
        sa.Column("prompt_version", sa.Unicode(32), nullable=False),
        sa.Column("outcome", sa.Unicode(16), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("ai_decisions")
    op.drop_table("healing_proposals")
    with op.batch_alter_table("run_steps") as batch:
        batch.drop_column("page")
        batch.drop_column("target")
