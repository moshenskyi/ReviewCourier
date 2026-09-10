from datetime import datetime
from typing import TYPE_CHECKING
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Integer, LargeBinary, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.clock import utc_now
from app.extensions import db
from app.providers.domain import ConnectionStatus, ProviderType

if TYPE_CHECKING:
    from app.apps.models import MobileApp
    from app.workspaces.models import Workspace


class ProviderConnection(db.Model):
    __tablename__ = "provider_connections"
    __table_args__ = (
        CheckConstraint("provider IN ('google_play')", name="ck_provider_connections_provider"),
        CheckConstraint(
            "status IN ('connected', 'retrying', 'needs_attention')",
            name="ck_provider_connections_status",
        ),
        db.UniqueConstraint("workspace_id", "provider", name="uq_provider_connections_workspace"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    workspace_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False
    )
    provider: Mapped[str] = mapped_column(
        String(32), nullable=False, default=ProviderType.GOOGLE_PLAY.value
    )
    encrypted_access_data: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    credential_nonce: Mapped[bytes] = mapped_column(LargeBinary(12), nullable=False)
    encryption_key_version: Mapped[int] = mapped_column(Integer, nullable=False)
    provider_account_id: Mapped[str] = mapped_column(String(255), nullable=False)
    account_email: Mapped[str] = mapped_column(String(320), nullable=False)
    status: Mapped[str] = mapped_column(
        String(32), nullable=False, default=ConnectionStatus.CONNECTED.value
    )
    last_error_code: Mapped[str | None] = mapped_column(String(64))
    last_error_message: Mapped[str | None] = mapped_column(String(500))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now
    )

    workspace: Mapped["Workspace"] = relationship(back_populates="provider_connections")
    apps: Mapped[list["MobileApp"]] = relationship(
        back_populates="provider_connection", cascade="all, delete-orphan"
    )
