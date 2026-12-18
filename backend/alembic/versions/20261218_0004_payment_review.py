"""Record manual payment decisions."""

from alembic import op
import sqlalchemy as sa

revision = "20261218_0004"
down_revision = "20261218_0003"


def upgrade():
    with op.batch_alter_table("payments") as batch:
        batch.add_column(sa.Column("reviewed_by", sa.Integer()))
        batch.add_column(sa.Column("reviewed_at", sa.DateTime(timezone=True)))
        batch.create_foreign_key(
            "fk_payment_reviewer", "users", ["reviewed_by"], ["id"]
        )


def downgrade():
    with op.batch_alter_table("payments") as batch:
        batch.drop_constraint("fk_payment_reviewer", type_="foreignkey")
        batch.drop_column("reviewed_at")
        batch.drop_column("reviewed_by")
