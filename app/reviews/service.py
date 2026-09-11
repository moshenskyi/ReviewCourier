import hashlib
import json
from datetime import datetime
from typing import Any
from uuid import uuid4

from app.providers.google_play.schemas import GoogleReview
from app.reviews.domain import NormalizedReview, ReviewEventType, ReviewUpsertResult
from app.reviews.models import Review
from app.reviews.repository import ReviewRepository

_CONTENT_FIELDS = (
    "title",
    "body",
    "rating",
    "author_name",
    "locale",
    "country",
    "app_version_name",
    "app_version_code",
    "device",
)


def upsert_review(
    repository: ReviewRepository,
    normalized: NormalizedReview,
    raw_review: GoogleReview,
    now: datetime,
) -> ReviewUpsertResult:
    content_hash = normalized_content_hash(normalized)
    raw_payload = raw_review.model_dump(mode="json", by_alias=True)
    event_payload = _event_payload(normalized)
    review = repository.get_by_external_id(
        normalized.app_id, normalized.provider, normalized.external_id
    )
    if review is None:
        review = Review()
        review.id = uuid4()
        review.first_seen_at = now
        review.created_at = now
        _apply_normalized(review, normalized, content_hash, raw_payload, now)
        repository.add_review(review)
        repository.flush()
        event = repository.add_event(
            review,
            ReviewEventType.CREATED.value,
            content_hash,
            _revision_key(content_hash, now),
            event_payload,
            now,
        )
        return ReviewUpsertResult(created=1, event_ids=(event.id,))

    review.last_seen_at = now
    review.raw_payload = raw_payload
    review.provider_created_at = normalized.provider_created_at
    review.provider_updated_at = normalized.provider_updated_at
    if review.content_hash == content_hash:
        return ReviewUpsertResult(unchanged=1)

    _apply_normalized(review, normalized, content_hash, raw_payload, now)
    event = repository.add_event(
        review,
        ReviewEventType.UPDATED.value,
        content_hash,
        _revision_key(content_hash, now),
        event_payload,
        now,
    )
    return ReviewUpsertResult(updated=1, event_ids=(event.id,))


def normalized_content_hash(review: NormalizedReview) -> str:
    value = {field: getattr(review, field) for field in _CONTENT_FIELDS}
    encoded = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(encoded.encode()).hexdigest()


def _apply_normalized(
    target: Review,
    source: NormalizedReview,
    content_hash: str,
    raw_payload: dict[str, Any],
    now: datetime,
) -> None:
    target.app_id = source.app_id
    target.provider = source.provider
    target.external_id = source.external_id
    for field in _CONTENT_FIELDS:
        setattr(target, field, getattr(source, field))
    target.provider_created_at = source.provider_created_at
    target.provider_updated_at = source.provider_updated_at
    target.content_hash = content_hash
    target.raw_payload = raw_payload
    target.last_seen_at = now
    target.updated_at = now


def _event_payload(review: NormalizedReview) -> dict[str, object]:
    return {
        "provider": review.provider,
        "external_id": review.external_id,
        **{field: getattr(review, field) for field in _CONTENT_FIELDS},
        "provider_created_at": _isoformat(review.provider_created_at),
        "provider_updated_at": _isoformat(review.provider_updated_at),
    }


def _isoformat(value: datetime | None) -> str | None:
    return value.isoformat() if value is not None else None


def _revision_key(content_hash: str, seen_at: datetime) -> str:
    return hashlib.sha256(f"{content_hash}:{seen_at.isoformat()}".encode()).hexdigest()
