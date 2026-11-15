from datetime import datetime
from typing import TYPE_CHECKING
from uuid import UUID, uuid4

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    String,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.clock import utc_now
from app.destinations.domain import DeliveryStatus, DestinationStatus, DestinationType
from app.extensions import db

if TYPE_CHECKING:
    from app.apps.models import MobileApp
    from app.reviews.models import NotificationEvent
    from app.workspaces.models import Workspace


class Destination(db.Model):
    __tablename__ = "destinations"
    __table_args__ = (
        CheckConstraint(
            "type IN ('telegram', 'slack', 'email', 'webhook')", name="ck_destinations_type"
        ),
        CheckConstraint(
            "status IN ('connected', 'retrying', 'needs_attention', 'disconnected', "
            "'pending_verification')",
            name="ck_destinations_status",
        ),
        UniqueConstraint("workspace_id", "type", name="uq_destinations_workspace_type"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    workspace_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False
    )
    type: Mapped[str] = mapped_column(
        String(32), nullable=False, default=DestinationType.TELEGRAM.value
    )
    label: Mapped[str] = mapped_column(String(255), nullable=False)
    encrypted_config: Mapped[bytes | None] = mapped_column(LargeBinary)
    config_nonce: Mapped[bytes | None] = mapped_column(LargeBinary(12))
    encryption_key_version: Mapped[int | None] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(
        String(32), nullable=False, default=DestinationStatus.CONNECTED.value
    )
    # Retained for rollback compatibility. Telegram cards are now automatic.
    review_card_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    last_success_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_error_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_error_code: Mapped[str | None] = mapped_column(String(64))
    last_error_message: Mapped[str | None] = mapped_column(String(500))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now
    )

    workspace: Mapped["Workspace"] = relationship(back_populates="destinations")
    app_rules: Mapped[list["AppDestinationRule"]] = relationship(
        back_populates="destination", cascade="all, delete-orphan"
    )
    deliveries: Mapped[list["Delivery"]] = relationship(
        back_populates="destination", cascade="all, delete-orphan"
    )


class TelegramConnectCode(db.Model):
    __tablename__ = "telegram_connect_codes"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    workspace_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, unique=True
    )
    code_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )


class DestinationEmailChallenge(db.Model):
    __tablename__ = "destination_email_challenges"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    destination_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("destinations.id", ondelete="CASCADE"), nullable=False, unique=True
    )
    code_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    attempt_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class TelegramUpdateReceipt(db.Model):
    __tablename__ = "telegram_update_receipts"

    update_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )


class AppDestinationRule(db.Model):
    __tablename__ = "app_destination_rules"
    __table_args__ = (
        CheckConstraint("min_rating BETWEEN 1 AND 5", name="ck_rules_min_rating"),
        CheckConstraint("max_rating BETWEEN 1 AND 5", name="ck_rules_max_rating"),
        CheckConstraint("min_rating <= max_rating", name="ck_rules_rating_range"),
        CheckConstraint("delivery_mode IN ('individual')", name="ck_rules_delivery_mode"),
        UniqueConstraint("app_id", "destination_id", name="uq_rules_app_destination"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    app_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("apps.id", ondelete="CASCADE"), nullable=False
    )
    destination_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("destinations.id", ondelete="CASCADE"), nullable=False
    )
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    min_rating: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    max_rating: Mapped[int] = mapped_column(Integer, nullable=False, default=5)
    notify_edits: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    delivery_mode: Mapped[str] = mapped_column(String(32), nullable=False, default="individual")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now
    )

    app: Mapped["MobileApp"] = relationship(back_populates="destination_rules")
    destination: Mapped[Destination] = relationship(back_populates="app_rules")


class Delivery(db.Model):
    __tablename__ = "deliveries"
    __table_args__ = (
        CheckConstraint(
            "status IN ('queued', 'sending', 'retrying', 'delivered', 'failed', 'filtered')",
            name="ck_deliveries_status",
        ),
        CheckConstraint(
            "presentation IS NULL OR presentation IN ('card', 'text_fallback')",
            name="ck_deliveries_presentation",
        ),
        CheckConstraint(
            "fallback_reason IS NULL OR (presentation IS NOT NULL AND "
            "presentation = 'text_fallback' AND fallback_reason IN "
            "('renderer_busy', 'renderer_unavailable', 'render_failed', 'content_too_large', "
            "'invalid_image', 'image_rejected'))",
            name="ck_deliveries_fallback_reason",
        ),
        UniqueConstraint("event_id", "destination_id", name="uq_deliveries_event_destination"),
        Index("ix_deliveries_due", "status", "available_at", "lease_expires_at"),
        Index("ix_deliveries_destination_created", "destination_id", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    event_id: Mapped[UUID | None] = mapped_column(
        Uuid, ForeignKey("notification_events.id", ondelete="CASCADE")
    )
    # Retain the issue identifier after verification for durable delivery history and retries.
    email_verification_id: Mapped[UUID | None] = mapped_column(Uuid)
    destination_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("destinations.id", ondelete="CASCADE"), nullable=False
    )
    status: Mapped[str] = mapped_column(
        String(32), nullable=False, default=DeliveryStatus.QUEUED.value
    )
    attempt_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    available_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )
    lease_token: Mapped[UUID | None] = mapped_column(Uuid)
    lease_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_attempt_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    provider_message_id: Mapped[str | None] = mapped_column(String(255))
    presentation: Mapped[str | None] = mapped_column(String(16))
    fallback_reason: Mapped[str | None] = mapped_column(String(32))
    error_code: Mapped[str | None] = mapped_column(String(64))
    error_message: Mapped[str | None] = mapped_column(String(500))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now
    )

    event: Mapped["NotificationEvent | None"] = relationship(back_populates="deliveries")
    destination: Mapped[Destination] = relationship(back_populates="deliveries")
