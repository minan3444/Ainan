"""teams: ownership columns and memberships

Revision ID: 0009
Revises: 0008
"""
from alembic import op
import sqlalchemy as sa

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None

TABLES = ("runs", "suites", "plans", "batches", "blocks")


def upgrade() -> None:
    op.create_table(
        "memberships",
        sa.Column("user_id", sa.Integer(), autoincrement=False, nullable=False),
        sa.Column("project_id", sa.Integer(), autoincrement=False, nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"]),
        sa.PrimaryKeyConstraint("user_id", "project_id"))
    for table in TABLES:  # var olan kayıtlar ilk ekibe aittir
        with op.batch_alter_table(table) as batch:
            batch.add_column(sa.Column("project_id", sa.Integer(), server_default="1",
                                       nullable=False))
            batch.create_index(f"ix_{table}_project_id", ["project_id"])
    # Var olan kullanıcılar erişimini kaybetmesin.
    op.execute("INSERT INTO memberships (user_id, project_id) "
               "SELECT users.id, projects.id FROM users, projects")


def downgrade() -> None:
    for table in TABLES:
        with op.batch_alter_table(table) as batch:
            batch.drop_index(f"ix_{table}_project_id")
            batch.drop_column("project_id")
    op.drop_table("memberships")
