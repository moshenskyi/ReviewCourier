"""Allow Slack destinations.

Revision ID: 0006_slack_destination
Revises: 0005_cron_polling
Create Date: 2026-09-11
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0006_slack_destination"
down_revision: str | Sequence[str] | None = "0005_cron_polling"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_constraint("ck_destinations_type", "destinations", type_="check")
    op.create_check_constraint(
        "ck_destinations_type", "destinations", "type IN ('telegram', 'slack')"
    )


def downgrade() -> None:
    op.execute("DELETE FROM destinations WHERE type = 'slack'")
    op.drop_constraint("ck_destinations_type", "destinations", type_="check")
    op.create_check_constraint("ck_destinations_type", "destinations", "type IN ('telegram')")
