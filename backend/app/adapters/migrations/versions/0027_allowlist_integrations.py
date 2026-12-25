"""allowed_hosts table; integrations.options

Revision ID: 0027
Revises: 0026
"""
from alembic import op
import sqlalchemy as sa

revision = "0027"
down_revision = "0026"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table("allowed_hosts",
                    sa.Column("id", sa.Integer(), sa.Identity(), primary_key=True),
                    sa.Column("host", sa.Unicode(260), nullable=False),
                    sa.Column("kind", sa.Unicode(16), nullable=False),
                    sa.Column("note", sa.Unicode(200), nullable=True),
                    sa.Column("added_by", sa.Unicode(64), nullable=False),
                    sa.Column("created_at", sa.DateTime(), nullable=False),
                    sa.UniqueConstraint("host", "kind", name="uq_allowed_hosts"))
    op.add_column("integrations", sa.Column("options", sa.UnicodeText(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("integrations") as batch:
        batch.drop_column("options")
    op.drop_table("allowed_hosts")
