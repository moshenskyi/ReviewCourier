"""Add durable polling, reviews, and notification events.

Revision ID: 0003_polling
Revises: 0002_google_play
Create Date: 2026-09-10
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0003_polling"
down_revision: str | Sequence[str] | None = "0002_google_play"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_constraint("ck_provider_connections_status", "provider_connections", type_="check")
    op.create_check_constraint(
        "ck_provider_connections_status",
        "provider_connections",
        "status IN ('connected', 'retrying', 'needs_attention')",
    )
    op.drop_constraint("ck_apps_status", "apps", type_="check")
    op.create_check_constraint(
        "ck_apps_status",
        "apps",
        "status IN ('connected', 'retrying', 'needs_attention')",
    )
    op.create_check_constraint(
        "ck_apps_poll_frequency_minutes",
        "apps",
        "poll_frequency_minutes BETWEEN 5 AND 10080",
    )
    op.add_column("apps", sa.Column("poll_lease_token", sa.Uuid(), nullable=True))
    op.add_column(
        "apps", sa.Column("poll_lease_expires_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.execute(
        sa.text("UPDATE apps SET next_poll_at = CURRENT_TIMESTAMP WHERE next_poll_at IS NULL")
    )
    op.create_index(
        "ix_apps_poll_due",
        "apps",
        ["status", "next_poll_at", "poll_lease_expires_at"],
    )

    op.create_table(
        "reviews",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("app_id", sa.Uuid(), nullable=False),
        sa.Column("provider", sa.String(length=32), nullable=False),
        sa.Column("external_id", sa.String(length=1024), nullable=False),
        sa.Column("rating", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(length=500), nullable=True),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("author_name", sa.String(length=500), nullable=True),
        sa.Column("locale", sa.String(length=64), nullable=True),
        sa.Column("country", sa.String(length=2), nullable=True),
        sa.Column("app_version_name", sa.String(length=255), nullable=True),
        sa.Column("app_version_code", sa.String(length=64), nullable=True),
        sa.Column("device", sa.String(length=255), nullable=True),
        sa.Column("provider_created_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("provider_updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("content_hash", sa.String(length=64), nullable=False),
        sa.Column("raw_payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("first_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("rating BETWEEN 1 AND 5", name="ck_reviews_rating"),
        sa.ForeignKeyConstraint(["app_id"], ["apps.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "app_id", "provider", "external_id", name="uq_reviews_app_provider_external"
        ),
    )
    op.create_index("ix_reviews_app_first_seen", "reviews", ["app_id", "first_seen_at"])

    op.create_table(
        "notification_events",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("app_id", sa.Uuid(), nullable=False),
        sa.Column("review_id", sa.Uuid(), nullable=False),
        sa.Column("event_type", sa.String(length=32), nullable=False),
        sa.Column("content_hash", sa.String(length=64), nullable=False),
        sa.Column("revision_key", sa.String(length=64), nullable=False),
        sa.Column("payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "event_type IN ('review.created', 'review.updated')",
            name="ck_notification_events_type",
        ),
        sa.ForeignKeyConstraint(["app_id"], ["apps.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["review_id"], ["reviews.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "review_id",
            "event_type",
            "revision_key",
            name="uq_notification_events_review_revision",
        ),
    )
    op.create_index(
        "ix_notification_events_app_created",
        "notification_events",
        ["app_id", "created_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_notification_events_app_created", table_name="notification_events")
    op.drop_table("notification_events")
    op.drop_index("ix_reviews_app_first_seen", table_name="reviews")
    op.drop_table("reviews")
    op.drop_index("ix_apps_poll_due", table_name="apps")
    op.drop_column("apps", "poll_lease_expires_at")
    op.drop_column("apps", "poll_lease_token")
    op.drop_constraint("ck_apps_poll_frequency_minutes", "apps", type_="check")
    op.execute(sa.text("UPDATE apps SET status = 'connected' WHERE status = 'retrying'"))
    op.drop_constraint("ck_apps_status", "apps", type_="check")
    op.create_check_constraint(
        "ck_apps_status", "apps", "status IN ('connected', 'needs_attention')"
    )
    op.execute(
        sa.text("UPDATE provider_connections SET status = 'connected' WHERE status = 'retrying'")
    )
    op.drop_constraint("ck_provider_connections_status", "provider_connections", type_="check")
    op.create_check_constraint(
        "ck_provider_connections_status",
        "provider_connections",
        "status IN ('connected', 'needs_attention')",
    )
