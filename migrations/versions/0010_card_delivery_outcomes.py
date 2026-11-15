"""Record card and text-fallback delivery outcomes.

Revision ID: 0010_card_delivery_outcomes
Revises: 0009_password_reset
Create Date: 2026-11-15
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0010_card_delivery_outcomes"
down_revision: str | Sequence[str] | None = "0009_password_reset"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("deliveries", sa.Column("presentation", sa.String(16), nullable=True))
    op.add_column("deliveries", sa.Column("fallback_reason", sa.String(32), nullable=True))
    op.create_check_constraint(
        "ck_deliveries_presentation",
        "deliveries",
        "presentation IS NULL OR presentation IN ('card', 'text_fallback')",
    )
    op.create_check_constraint(
        "ck_deliveries_fallback_reason",
        "deliveries",
        "fallback_reason IS NULL OR (presentation IS NOT NULL AND "
        "presentation = 'text_fallback' AND fallback_reason IN "
        "('renderer_busy', 'renderer_unavailable', 'render_failed', 'content_too_large', "
        "'invalid_image', 'image_rejected'))",
    )


def downgrade() -> None:
    op.drop_constraint("ck_deliveries_fallback_reason", "deliveries", type_="check")
    op.drop_constraint("ck_deliveries_presentation", "deliveries", type_="check")
    op.drop_column("deliveries", "fallback_reason")
    op.drop_column("deliveries", "presentation")
