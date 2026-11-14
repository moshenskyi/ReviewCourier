"""Add optional review-card delivery setting.

Revision ID: 0007_review_cards
Revises: 0006_slack_destination
Create Date: 2026-09-27
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0007_review_cards"
down_revision: str | Sequence[str] | None = "0006_slack_destination"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "destinations",
        sa.Column(
            "review_card_enabled",
            sa.Boolean(),
            server_default=sa.false(),
            nullable=False,
        ),
    )


def downgrade() -> None:
    op.drop_column("destinations", "review_card_enabled")
