"""Persist only aggregate Gemini attempts across restarts."""

from alembic import op
import sqlalchemy as sa

revision = "20261218_0006"
down_revision = "20261218_0005"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "chatbot_daily_calls",
        sa.Column("day", sa.Date(), primary_key=True),
        sa.Column("calls", sa.Integer(), nullable=False),
    )


def downgrade():
    op.drop_table("chatbot_daily_calls")
