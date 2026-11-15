"""Verified email and signed webhook destinations.

Revision ID: 0008_email_webhook
Revises: 0007_review_cards
Create Date: 2026-11-14
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0008_email_webhook"
down_revision: str | Sequence[str] | None = "0007_review_cards"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_constraint("ck_destinations_type", "destinations", type_="check")
    op.create_check_constraint(
        "ck_destinations_type", "destinations", "type IN ('telegram', 'slack', 'email', 'webhook')"
    )
    op.drop_constraint("ck_destinations_status", "destinations", type_="check")
    op.create_check_constraint(
        "ck_destinations_status",
        "destinations",
        "status IN ('connected', 'retrying', 'needs_attention', 'disconnected', "
        "'pending_verification')",
    )
    op.add_column("deliveries", sa.Column("email_verification_id", sa.Uuid(), nullable=True))
    op.create_table(
        "destination_email_challenges",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "destination_id",
            sa.Uuid(),
            sa.ForeignKey("destinations.id", ondelete="CASCADE"),
            nullable=False,
            unique=True,
        ),
        sa.Column("code_hash", sa.String(64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("attempt_count", sa.Integer(), nullable=False),
    )


def downgrade() -> None:
    # These destination types cannot be represented by the preceding schema.
    op.execute("DELETE FROM destinations WHERE type IN ('email', 'webhook')")
    op.drop_table("destination_email_challenges")
    op.drop_column("deliveries", "email_verification_id")
    op.drop_constraint("ck_destinations_type", "destinations", type_="check")
    op.create_check_constraint(
        "ck_destinations_type", "destinations", "type IN ('telegram', 'slack')"
    )
    op.drop_constraint("ck_destinations_status", "destinations", type_="check")
    op.create_check_constraint(
        "ck_destinations_status",
        "destinations",
        "status IN ('connected', 'retrying', 'needs_attention', 'disconnected')",
    )
