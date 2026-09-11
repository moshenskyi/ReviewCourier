from datetime import datetime
from typing import TYPE_CHECKING
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.apps.domain import AppStatus
from app.clock import utc_now
from app.extensions import db
from app.providers.domain import ProviderType

if TYPE_CHECKING:
    from app.destinations.models import AppDestinationRule
    from app.providers.models import ProviderConnection
    from app.reviews.models import NotificationEvent, Review
    from app.workspaces.models import Workspace


class MobileApp(db.Model):
    __tablename__ = "apps"
    __table_args__ = (
        CheckConstraint("provider IN ('google_play')", name="ck_apps_provider"),
        CheckConstraint(
            "status IN ('connected', 'retrying', 'needs_attention')", name="ck_apps_status"
        ),
        CheckConstraint(
            "poll_frequency_minutes BETWEEN 5 AND 10080",
            name="ck_apps_poll_frequency_minutes",
        ),
        Index("ix_apps_poll_due", "status", "next_poll_at", "poll_lease_expires_at"),
        UniqueConstraint(
            "workspace_id", "provider", "package_name", name="uq_apps_workspace_provider_package"
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    workspace_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False
    )
    provider_connection_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("provider_connections.id", ondelete="CASCADE"), nullable=False
    )
    provider: Mapped[str] = mapped_column(
        String(32), nullable=False, default=ProviderType.GOOGLE_PLAY.value
    )
    package_name: Mapped[str] = mapped_column(String(255), nullable=False)
    display_name: Mapped[str] = mapped_column(String(255), nullable=False)
    status: Mapped[str] = mapped_column(
        String(32), nullable=False, default=AppStatus.CONNECTED.value
    )
    poll_frequency_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=1440)
    last_polled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    next_poll_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    poll_lease_token: Mapped[UUID | None] = mapped_column(Uuid)
    poll_lease_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_verified_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now
    )

    workspace: Mapped["Workspace"] = relationship(back_populates="apps")
    provider_connection: Mapped["ProviderConnection"] = relationship(back_populates="apps")
    reviews: Mapped[list["Review"]] = relationship(
        back_populates="app", cascade="all, delete-orphan"
    )
    notification_events: Mapped[list["NotificationEvent"]] = relationship(
        back_populates="app", cascade="all, delete-orphan"
    )
    destination_rules: Mapped[list["AppDestinationRule"]] = relationship(
        back_populates="app", cascade="all, delete-orphan"
    )
