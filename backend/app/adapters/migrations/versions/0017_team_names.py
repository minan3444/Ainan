"""set, plan and block names are unique per team

Revision ID: 0017
Revises: 0016
"""
from alembic import op

revision = "0017"
down_revision = "0016"
branch_labels = None
depends_on = None

TABLES = ("suites", "plans", "blocks")
NAMING = {"uq": "uq_%(table_name)s_%(column_0_name)s"}  # SQLite'ta eski kısıt adsızdır

# Eski "yalnız ad" kısıtının adını veritabanı kendisi vermiştir.
FIND_AND_DROP = {
    "mssql": """DECLARE @name sysname = (SELECT name FROM sys.key_constraints
  WHERE parent_object_id = OBJECT_ID('{table}') AND type = 'UQ');
EXEC('ALTER TABLE {table} DROP CONSTRAINT ' + @name)""",
    "oracle": """BEGIN
  FOR c IN (SELECT constraint_name FROM user_constraints
            WHERE table_name = UPPER('{table}') AND constraint_type = 'U') LOOP
    EXECUTE IMMEDIATE 'ALTER TABLE {table} DROP CONSTRAINT ' || c.constraint_name;
  END LOOP;
END;""",
}


def upgrade() -> None:
    dialect = op.get_context().dialect.name
    for table in TABLES:
        new = f"uq_{table}_team_name"
        if dialect == "sqlite":
            with op.batch_alter_table(table, naming_convention=NAMING) as batch:
                batch.drop_constraint(f"uq_{table}_name", type_="unique")
                batch.create_unique_constraint(new, ["project_id", "name"])
            continue
        if dialect in FIND_AND_DROP:
            op.execute(FIND_AND_DROP[dialect].format(table=table))
        else:  # PostgreSQL "tablo_name_key", MySQL/MariaDB "name"
            old = f"{table}_name_key" if dialect == "postgresql" else "name"
            op.drop_constraint(old, table, type_="unique")
        op.create_unique_constraint(new, table, ["project_id", "name"])


def downgrade() -> None:
    for table in TABLES:  # aynı ad iki ekipte varsa geri dönüş başarısız olur
        with op.batch_alter_table(table) as batch:
            batch.drop_constraint(f"uq_{table}_team_name", type_="unique")
            batch.create_unique_constraint(f"uq_{table}_name", ["name"])
