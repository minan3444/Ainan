"""db_accounts, db_connections: testlerin sorgu çalıştırdığı veritabanları

Revision ID: 0036
Revises: 0035
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import mysql

revision = "0036"
down_revision = "0035"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table("db_accounts",
                    sa.Column("id", sa.Integer(), sa.Identity(), primary_key=True),
                    sa.Column("name", sa.Unicode(60), nullable=False),
                    sa.Column("username", sa.Unicode(100), nullable=False),
                    sa.Column("secret", sa.UnicodeText(), nullable=False),
                    sa.UniqueConstraint("name", name="uq_db_accounts_name"))
    op.create_table("db_connections",
                    sa.Column("id", sa.Integer(), sa.Identity(), primary_key=True),
                    sa.Column("name", sa.Unicode(60), nullable=False),
                    sa.Column("kind", sa.Unicode(16), nullable=False),
                    sa.Column("host", sa.Unicode(200), nullable=False),
                    sa.Column("port", sa.Integer(), nullable=True),
                    sa.Column("database", sa.Unicode(128), nullable=False),
                    sa.Column("account_id", sa.Integer(), sa.ForeignKey("db_accounts.id"), nullable=True),
                    sa.Column("verify", sa.Boolean(), nullable=False, server_default=sa.true()),
                    sa.Column("teams", sa.UnicodeText().with_variant(mysql.LONGTEXT(), "mysql", "mariadb"),
                              nullable=True),
                    sa.UniqueConstraint("name", name="uq_db_connections_name"))


def downgrade() -> None:
    op.drop_table("db_connections")
    op.drop_table("db_accounts")
