"""remote agents, pipeline keys and run targets

Revision ID: 0012
Revises: 0011
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import mssql, mysql, oracle

revision = "0012"
down_revision = "0011"
branch_labels = None
depends_on = None

Timestamp = (sa.DateTime().with_variant(mssql.DATETIME2(), "mssql")
             .with_variant(mysql.DATETIME(fsp=6), "mysql", "mariadb")
             .with_variant(oracle.TIMESTAMP(), "oracle"))


def upgrade() -> None:
    op.create_table(
        "agents",
        sa.Column("id", sa.Integer(), sa.Identity(), nullable=False),
        sa.Column("name", sa.Unicode(100), nullable=False),
        sa.Column("kind", sa.Unicode(10), nullable=False),
        sa.Column("group_name", sa.Unicode(100), nullable=True),
        sa.Column("token_hash", sa.Unicode(64), nullable=False),
        sa.Column("project_id", sa.Integer(), nullable=True),
        sa.Column("active", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("expires_at", Timestamp, nullable=True),
        sa.Column("last_seen", Timestamp, nullable=True),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name"),
        sa.UniqueConstraint("token_hash"))
    with op.batch_alter_table("runs") as batch:
        batch.add_column(sa.Column("target", sa.Unicode(100), nullable=True))
        batch.add_column(sa.Column("agent_id", sa.Integer(), nullable=True))
        batch.create_foreign_key("fk_runs_agent", "agents", ["agent_id"], ["id"])
    with op.batch_alter_table("plans") as batch:
        batch.add_column(sa.Column("target", sa.Unicode(100), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("plans") as batch:
        batch.drop_column("target")
    with op.batch_alter_table("runs") as batch:
        batch.drop_constraint("fk_runs_agent", type_="foreignkey")
        batch.drop_column("agent_id")
        batch.drop_column("target")
    op.drop_table("agents")
