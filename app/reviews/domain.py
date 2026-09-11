from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from uuid import UUID


@dataclass(frozen=True, slots=True)
class NormalizedReview:
    provider: str
    external_id: str
    app_id: UUID
    title: str | None
    body: str
    rating: int
    author_name: str | None
    locale: str | None
    country: str | None
    app_version_name: str | None
    app_version_code: str | None
    device: str | None
    provider_created_at: datetime | None
    provider_updated_at: datetime | None


class ReviewEventType(StrEnum):
    CREATED = "review.created"
    UPDATED = "review.updated"


@dataclass(frozen=True, slots=True)
class ReviewUpsertResult:
    created: int = 0
    updated: int = 0
    unchanged: int = 0
    event_ids: tuple[UUID, ...] = ()
