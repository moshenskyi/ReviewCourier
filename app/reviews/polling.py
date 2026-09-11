from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from random import SystemRandom
from typing import Protocol
from uuid import UUID

from sqlalchemy.orm import Session

from app.apps.domain import AppStatus
from app.apps.repository import AppRepository
from app.destinations.service import create_deliveries_for_events
from app.providers.domain import ConnectionStatus
from app.providers.errors import ConnectionNeedsAttentionError, ProviderError
from app.providers.google_play.mapper import map_review
from app.providers.google_play.schemas import GoogleReview, OAuthCredential, ReviewsListResponse
from app.providers.service import decrypt_google_credential, store_google_credential
from app.reviews.domain import ReviewUpsertResult
from app.reviews.repository import ReviewRepository
from app.reviews.service import upsert_review
from app.security.credentials import CredentialCipher

_MAX_PAGES_PER_POLL = 100


class ReviewsClient(Protocol):
    def list_reviews(
        self,
        access_token: str,
        package_name: str,
        *,
        page_token: str | None = None,
        max_results: int = 100,
    ) -> ReviewsListResponse: ...


class TokenRefresher(Protocol):
    def refresh(self, refresh_token: str) -> OAuthCredential: ...


@dataclass(frozen=True, slots=True)
class PollResult:
    status: str
    fetched: int = 0
    created: int = 0
    updated: int = 0
    unchanged: int = 0


def poll_google_play_app(
    session: Session,
    app_id: UUID,
    lease_token: UUID,
    cipher: CredentialCipher,
    reviews_client: ReviewsClient,
    token_refresher: TokenRefresher,
    *,
    now: datetime,
) -> PollResult:
    apps = AppRepository(session)
    mobile_app = apps.get_claimed_without_lock(app_id, lease_token, now)
    if mobile_app is None:
        session.rollback()
        return PollResult(status="stale")

    connection = mobile_app.provider_connection
    package_name = mobile_app.package_name
    credential = decrypt_google_credential(connection, cipher)
    if _is_expired(credential):
        if credential.refresh_token is None:
            session.rollback()
            raise ConnectionNeedsAttentionError(
                "Reconnect Google Play to continue.", code="oauth_refresh_required"
            )
        refreshed = token_refresher.refresh(credential.refresh_token)
        refreshed.refresh_token = refreshed.refresh_token or credential.refresh_token
        refreshed.scope = refreshed.scope or credential.scope
        credential = refreshed
        store_google_credential(connection, credential, cipher)
        session.commit()
    else:
        # Do not hold a database transaction open while calling Google.
        session.rollback()

    fetched = _fetch_all_reviews(reviews_client, credential.access_token, package_name)

    mobile_app = apps.get_claimed(app_id, lease_token, now)
    if mobile_app is None:
        session.rollback()
        return PollResult(status="stale", fetched=len(fetched))

    totals = ReviewUpsertResult()
    reviews = ReviewRepository(session)
    for raw_review in fetched:
        outcome = upsert_review(reviews, map_review(raw_review, app_id), raw_review, now)
        totals = ReviewUpsertResult(
            created=totals.created + outcome.created,
            updated=totals.updated + outcome.updated,
            unchanged=totals.unchanged + outcome.unchanged,
            event_ids=totals.event_ids + outcome.event_ids,
        )

    create_deliveries_for_events(session, totals.event_ids, now=now)

    mobile_app.last_polled_at = now
    mobile_app.next_poll_at = now + _poll_delay(mobile_app.poll_frequency_minutes)
    mobile_app.poll_lease_token = None
    mobile_app.poll_lease_expires_at = None
    mobile_app.status = AppStatus.CONNECTED.value
    connection = mobile_app.provider_connection
    connection.status = ConnectionStatus.CONNECTED.value
    connection.last_error_code = None
    connection.last_error_message = None
    session.commit()
    return PollResult(
        status="completed",
        fetched=len(fetched),
        created=totals.created,
        updated=totals.updated,
        unchanged=totals.unchanged,
    )


def record_transient_poll_failure(
    session: Session,
    app_id: UUID,
    lease_token: UUID,
    error: ProviderError,
    *,
    now: datetime,
    retry_in: timedelta | None,
) -> bool:
    session.rollback()
    mobile_app = AppRepository(session).get_claimed(app_id, lease_token, now)
    if mobile_app is None:
        session.rollback()
        return False
    mobile_app.status = AppStatus.RETRYING.value
    mobile_app.provider_connection.status = ConnectionStatus.RETRYING.value
    mobile_app.provider_connection.last_error_code = error.code
    mobile_app.provider_connection.last_error_message = "Google Play is temporarily unavailable."
    if retry_in is None:
        mobile_app.poll_lease_token = None
        mobile_app.poll_lease_expires_at = None
        mobile_app.next_poll_at = now + _poll_delay(mobile_app.poll_frequency_minutes)
    else:
        mobile_app.poll_lease_expires_at = now + retry_in + timedelta(minutes=5)
    session.commit()
    return True


def record_attention_required(
    session: Session,
    app_id: UUID,
    lease_token: UUID,
    error: ProviderError,
    *,
    now: datetime,
) -> bool:
    session.rollback()
    mobile_app = AppRepository(session).get_claimed(app_id, lease_token, now)
    if mobile_app is None:
        session.rollback()
        return False
    mobile_app.status = AppStatus.NEEDS_ATTENTION.value
    mobile_app.poll_lease_token = None
    mobile_app.poll_lease_expires_at = None
    connection = mobile_app.provider_connection
    connection.status = ConnectionStatus.NEEDS_ATTENTION.value
    connection.last_error_code = error.code
    connection.last_error_message = "Reconnect Google Play or review package permissions."
    session.commit()
    return True


def _fetch_all_reviews(
    client: ReviewsClient, access_token: str, package_name: str
) -> list[GoogleReview]:
    reviews: list[GoogleReview] = []
    page_token: str | None = None
    seen_tokens: set[str] = set()
    for _ in range(_MAX_PAGES_PER_POLL):
        response = client.list_reviews(
            access_token, package_name, page_token=page_token, max_results=100
        )
        reviews.extend(response.reviews)
        next_token = (
            response.token_pagination.next_page_token
            if response.token_pagination is not None
            else None
        )
        if not next_token:
            return reviews
        if next_token in seen_tokens:
            raise ConnectionNeedsAttentionError(
                "Google Play returned invalid pagination data.",
                code="invalid_pagination",
            )
        seen_tokens.add(next_token)
        page_token = next_token
    raise ConnectionNeedsAttentionError(
        "Google Play returned too many review pages.", code="pagination_limit"
    )


def _is_expired(credential: OAuthCredential) -> bool:
    return (
        credential.expires_at is not None
        and credential.expires_at <= datetime.now(UTC).timestamp() + 30
    )


def _poll_delay(frequency_minutes: int) -> timedelta:
    jitter_ceiling_seconds = min(frequency_minutes * 6, 15 * 60)
    jitter_seconds = SystemRandom().randint(0, jitter_ceiling_seconds)
    return timedelta(minutes=frequency_minutes, seconds=jitter_seconds)
