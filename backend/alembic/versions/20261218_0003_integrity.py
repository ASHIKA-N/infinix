"""Enforce checkout, payment and inventory invariants."""

from alembic import op
import sqlalchemy as sa

revision = "20261218_0003"
down_revision = "20261218_0002"


def upgrade():
    predicate = sa.text("status='SUCCESS'")
    op.create_index(
        "uq_one_success_per_order",
        "payments",
        ["order_id"],
        unique=True,
        sqlite_where=predicate,
        postgresql_where=predicate,
    )
    with op.batch_alter_table("menu_items") as batch:
        batch.create_check_constraint(
            "ck_stock_nonnegative", "stock IS NULL OR stock >= 0"
        )


def downgrade():
    with op.batch_alter_table("menu_items") as batch:
        batch.drop_constraint("ck_stock_nonnegative", type_="check")
    op.drop_index("uq_one_success_per_order", table_name="payments")
