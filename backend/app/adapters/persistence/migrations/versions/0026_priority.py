"""tests: priority and platform; plans: priority filter; batches: which plan

Revision ID: 0026
Revises: 0025
"""
from alembic import context, op
import sqlalchemy as sa
import yaml

revision = "0026"
down_revision = "0025"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("tests", sa.Column("priority", sa.Unicode(2), server_default="P2", nullable=True))
    op.add_column("tests", sa.Column("platform", sa.Unicode(10), server_default="web", nullable=True))
    op.add_column("plans", sa.Column("priorities", sa.Unicode(10), nullable=True))
    op.add_column("batches", sa.Column("plan_id", sa.Integer(), nullable=True))
    op.create_index("ix_batches_plan_id", "batches", ["plan_id"])
    # Eski koşumların planı başlıktan bulunur ("Plan: ad" veya "Plan: ad (… atlandı)")
    plans = sa.table("plans", sa.column("id"), sa.column("name"), sa.column("project_id"))
    batches = sa.table("batches", sa.column("title"), sa.column("project_id"), sa.column("plan_id"))
    name = sa.literal("Plan: ") + plans.c.name
    op.execute(batches.update().values(plan_id=sa.select(sa.func.min(plans.c.id)).where(
        plans.c.project_id == batches.c.project_id,
        sa.or_(batches.c.title == name, batches.c.title.startswith(name + " ("))).scalar_subquery()))
    if not context.is_offline_mode():  # kayıtlı mobil senaryoların türü son sürümünden okunur
        bind = op.get_bind()
        latest = {test_id: source for test_id, source in bind.execute(sa.text(
            "SELECT test_id, source FROM test_versions ORDER BY test_id, number"))}
        for test_id, source in latest.items():
            try:
                platform = (yaml.safe_load(source) or {}).get("platform")
            except (yaml.YAMLError, AttributeError):
                continue
            if platform in ("android", "ios"):
                bind.execute(sa.text("UPDATE tests SET platform = :p WHERE id = :i"), {"p": platform, "i": test_id})


def downgrade() -> None:
    op.drop_index("ix_batches_plan_id", "batches")
    with op.batch_alter_table("batches") as batch:
        batch.drop_column("plan_id")
    with op.batch_alter_table("plans") as batch:
        batch.drop_column("priorities")
    with op.batch_alter_table("tests") as batch:
        batch.drop_column("platform")
        batch.drop_column("priority")
