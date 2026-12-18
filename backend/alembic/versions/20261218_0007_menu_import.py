"""Private menu import review history."""

from alembic import op
import sqlalchemy as sa

revision = "20261218_0007"
down_revision = "20261218_0006"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "menu_imports",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "administrator_id",
            sa.Integer(),
            sa.ForeignKey("users.id"),
            nullable=False,
            index=True,
        ),
        sa.Column("created", sa.DateTime(timezone=True), nullable=False, index=True),
        sa.Column("published", sa.DateTime(timezone=True)),
        sa.Column("model", sa.String(), nullable=False),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("images", sa.Integer(), nullable=False),
        sa.Column("digest", sa.String(), nullable=False, index=True),
        sa.Column("extraction", sa.JSON(), nullable=False),
        sa.Column("error", sa.String()),
        sa.Column("result", sa.JSON(), nullable=False),
    )


def downgrade():
    op.drop_table("menu_imports")
