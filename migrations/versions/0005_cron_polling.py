"""Add cron polling execution history.

Revision ID: 0005_cron_polling
Revises: 0004_telegram_destination
Create Date: 2026-09-11
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0005_cron_polling"
down_revision: str | Sequence[str] | None = "0004_telegram_destination"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "polling_executions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("apps_processed", sa.Integer(), nullable=False),
        sa.Column("reviews_discovered", sa.Integer(), nullable=False),
        sa.Column("failures", sa.Integer(), nullable=False),
        sa.Column("error_message", sa.String(length=500), nullable=True),
        sa.CheckConstraint(
            "status IN ('running', 'completed', 'failed')",
            name="ck_polling_executions_status",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_polling_executions_started", "polling_executions", ["started_at"])


def downgrade() -> None:
    op.drop_index("ix_polling_executions_started", table_name="polling_executions")
    op.drop_table("polling_executions")
