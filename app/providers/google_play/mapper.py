from datetime import UTC, datetime
from uuid import UUID

from app.providers.domain import ProviderType
from app.providers.errors import PermanentProviderError
from app.providers.google_play.schemas import GoogleReview, ProviderTimestamp, UserComment
from app.reviews.domain import NormalizedReview


def map_review(review: GoogleReview, app_id: UUID) -> NormalizedReview:
    user_comments = [comment.user_comment for comment in review.comments if comment.user_comment]
    if not user_comments:
        raise PermanentProviderError("Google returned a review without a user comment.")

    latest = max(enumerate(user_comments), key=lambda item: _timestamp_sort_key(*item))[1]
    timestamps: list[datetime] = []
    for comment in user_comments:
        timestamp = _to_datetime(comment.last_modified)
        if timestamp is not None:
            timestamps.append(timestamp)
    title, body = _split_title_and_body(latest.text)
    metadata = latest.device_metadata
    device = metadata.product_name if metadata and metadata.product_name else latest.device

    return NormalizedReview(
        provider=ProviderType.GOOGLE_PLAY.value,
        external_id=review.review_id,
        app_id=app_id,
        title=title,
        body=body,
        rating=latest.star_rating,
        author_name=review.author_name,
        locale=latest.reviewer_language,
        country=None,
        app_version_name=latest.app_version_name,
        app_version_code=(
            str(latest.app_version_code) if latest.app_version_code is not None else None
        ),
        device=device,
        provider_created_at=min(timestamps) if timestamps else None,
        provider_updated_at=max(timestamps) if timestamps else None,
    )


def _timestamp_sort_key(index: int, comment: UserComment) -> tuple[datetime, int]:
    timestamp = _to_datetime(comment.last_modified) or datetime.min.replace(tzinfo=UTC)
    return timestamp, index


def _to_datetime(value: ProviderTimestamp | None) -> datetime | None:
    if value is None:
        return None
    try:
        return datetime.fromtimestamp(int(value.seconds) + value.nanos / 1_000_000_000, tz=UTC)
    except (OverflowError, ValueError) as error:
        raise PermanentProviderError("Google returned an invalid review timestamp.") from error


def _split_title_and_body(text: str) -> tuple[str | None, str]:
    title, separator, body = text.partition("\t")
    if not separator:
        return None, text.strip()
    normalized_title = title.strip() or None
    return normalized_title, body.strip()
