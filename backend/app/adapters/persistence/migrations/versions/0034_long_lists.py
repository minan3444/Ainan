"""MySQL: suites.test_ids, batches.skipped, audit_log.detail LONGTEXT olur (TEXT 64 KB ile sınırlı)

Diğer veritabanlarında bu sütunlar zaten sınırsızdır.

Revision ID: 0034
Revises: 0033
"""
from alembic import op
from sqlalchemy.dialects import mysql

revision = "0034"
down_revision = "0033"
branch_labels = None
depends_on = None

COLUMNS = (("suites", "test_ids", False), ("batches", "skipped", True), ("audit_log", "detail", False))


def _change(kind) -> None:
    if op.get_bind().dialect.name in ("mysql", "mariadb"):
        for table, column, nullable in COLUMNS:
            op.alter_column(table, column, type_=kind, existing_nullable=nullable)


def upgrade() -> None:
    _change(mysql.LONGTEXT())


def downgrade() -> None:
    _change(mysql.TEXT())
