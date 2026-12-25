"""products (projects shown in the UI) and tests.product_id

Revision ID: 0023
Revises: 0022
"""
from alembic import op
import sqlalchemy as sa

revision = "0023"
down_revision = "0022"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table("products", sa.Column("id", sa.Integer(), sa.Identity(), primary_key=True),
                    sa.Column("project_id", sa.Integer(), server_default="1", nullable=False),
                    sa.Column("name", sa.Unicode(100), nullable=False),
                    sa.UniqueConstraint("project_id", "name", name="uq_products_team_name"))
    op.create_index("ix_products_project_id", "products", ["project_id"])
    with op.batch_alter_table("tests") as batch:
        batch.add_column(sa.Column("product_id", sa.Integer(), nullable=True))
        batch.create_foreign_key("fk_tests_product", "products", ["product_id"], ["id"])


def downgrade() -> None:
    with op.batch_alter_table("tests") as batch:
        batch.drop_constraint("fk_tests_product", type_="foreignkey")
        batch.drop_column("product_id")
    op.drop_table("products")
