"""data_tables: ortak veri tabloları; runs: satır adı ve satır kopyası

Revision ID: 0037
Revises: 0036
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import mysql

revision = "0037"
down_revision = "0036"
branch_labels = None
depends_on = None

LONG_TEXT = sa.UnicodeText().with_variant(mysql.LONGTEXT(), "mysql", "mariadb")


def upgrade() -> None:
    op.create_table("data_tables",
                    sa.Column("project_id", sa.Integer(), nullable=False, server_default="1"),
                    sa.Column("id", sa.Integer(), sa.Identity(), primary_key=True),
                    sa.Column("name", sa.Unicode(100), nullable=False),
                    sa.Column("rows", LONG_TEXT, nullable=False),
                    sa.Column("updated_by", sa.Unicode(64), nullable=False),
                    sa.UniqueConstraint("project_id", "name", name="uq_data_tables_team_name"))
    op.create_index("ix_data_tables_project_id", "data_tables", ["project_id"])
    with op.batch_alter_table("runs") as batch:
        batch.add_column(sa.Column("data_label", sa.Unicode(100), nullable=True))
        batch.add_column(sa.Column("data_values", LONG_TEXT, nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("runs") as batch:
        batch.drop_column("data_values")
        batch.drop_column("data_label")
    op.drop_table("data_tables")
