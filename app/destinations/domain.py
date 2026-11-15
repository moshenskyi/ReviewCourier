from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from uuid import UUID

from app.rendering.domain import CardFallbackReason, ReviewCardData


class DestinationType(StrEnum):
    TELEGRAM = "telegram"
    SLACK = "slack"
    EMAIL = "email"
    WEBHOOK = "webhook"


class DestinationStatus(StrEnum):
    PENDING_VERIFICATION = "pending_verification"
    CONNECTED = "connected"
    RETRYING = "retrying"
    NEEDS_ATTENTION = "needs_attention"
    DISCONNECTED = "disconnected"


class DeliveryStatus(StrEnum):
    QUEUED = "queued"
    SENDING = "sending"
    RETRYING = "retrying"
    DELIVERED = "delivered"
    FAILED = "failed"
    FILTERED = "filtered"


@dataclass(frozen=True, slots=True)
class ConnectCodeIssue:
    code: str
    expires_at: datetime


@dataclass(frozen=True, slots=True)
class DeliveryClaim:
    delivery_id: UUID
    lease_token: UUID


@dataclass(frozen=True, slots=True)
class TelegramMessage:
    chat_id: str
    text: str
    review_card: ReviewCardData | None = None
    fallback_reason: CardFallbackReason | None = None


@dataclass(frozen=True, slots=True)
class SlackMessage:
    webhook_url: str
    text: str
    blocks: list[dict[str, object]]
    attachments: list[dict[str, object]]


@dataclass(frozen=True, slots=True, repr=False)
class EmailMessage:
    email: str
    subject: str
    text: str
    idempotency_key: str
    html: str | None = None


@dataclass(frozen=True, slots=True, repr=False)
class WebhookMessage:
    url: str
    signing_secret: str
    body: bytes
    delivery_id: UUID


@dataclass(frozen=True, slots=True)
class DeliveryResult:
    provider_message_id: str


class TelegramConnectResult(StrEnum):
    CONNECTED = "connected"
    DUPLICATE = "duplicate"
    INVALID_CODE = "invalid_code"
    IGNORED = "ignored"
