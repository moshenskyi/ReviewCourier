import json
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any, cast
from uuid import uuid4

import httpx
from flask import Flask
from pytest import MonkeyPatch
from werkzeug.test import TestResponse

from app.apps.domain import AppStatus
from app.apps.models import MobileApp
from app.apps.repository import AppRepository
from app.destinations.domain import DeliveryResult, EmailMessage, WebhookMessage
from app.destinations.email import EmailClient, set_email_client
from app.destinations.models import Delivery
from app.destinations.repository import DeliveryRepository
from app.destinations.schemas import TelegramUpdate
from app.destinations.service import (
    connect_email,
    connect_telegram_from_update,
    connect_webhook,
    issue_telegram_connect_code,
    prepare_claimed_delivery,
    verify_destination_email,
)
from app.destinations.telegram import TelegramClient, set_telegram_client
from app.destinations.webhook import WebhookClient, set_webhook_client
from app.extensions import db, get_db_session
from app.providers.domain import ConnectionStatus, ProviderType
from app.providers.errors import ConnectionNeedsAttentionError, TransientProviderError
from app.providers.google_play.schemas import OAuthCredential, ReviewsListResponse
from app.providers.models import ProviderConnection
from app.providers.service import connect_google_play, credential_cipher_from_config
from app.rendering.domain import ReviewCardData
from app.rendering.review_card import set_review_card_renderer
from app.reviews.models import NotificationEvent, Review
from app.reviews.polling import (
    poll_google_play_app,
    record_attention_required,
    record_transient_poll_failure,
)
from app.tasks.delivery import deliver_external, deliver_telegram
from app.workspaces.models import Workspace

Signup = Callable[..., TestResponse]


class StaticTokenRefresher:
    def refresh(self, refresh_token: str) -> OAuthCredential:
        raise AssertionError(f"unexpected token refresh for {refresh_token}")


class PagedReviewsClient:
    def __init__(self, review_text: str, timestamp: int = 1_700_000_000) -> None:
        self.review_text = review_text
        self.timestamp = timestamp
        self.page_tokens: list[str | None] = []

    def list_reviews(
        self,
        access_token: str,
        package_name: str,
        *,
        page_token: str | None = None,
        max_results: int = 100,
    ) -> ReviewsListResponse:
        assert access_token == "access-secret"
        assert package_name == "com.example.polling"
        assert max_results == 100
        self.page_tokens.append(page_token)
        if page_token is None:
            return ReviewsListResponse.model_validate(
                {
                    "reviews": [_review_payload("review-1", self.review_text, self.timestamp)],
                    "tokenPagination": {"nextPageToken": "page-2"},
                }
            )
        assert page_token == "page-2"
        return ReviewsListResponse.model_validate(
            {"reviews": [_review_payload("review-2", "Solid app", self.timestamp)]}
        )


def _review_payload(review_id: str, text: str, timestamp: int) -> dict[str, object]:
    return {
        "reviewId": review_id,
        "authorName": "Reviewer",
        "comments": [
            {
                "userComment": {
                    "text": text,
                    "starRating": 5,
                    "reviewerLanguage": "en",
                    "lastModified": {"seconds": str(timestamp), "nanos": 0},
                }
            }
        ],
    }


def _connected_app(app: Flask, signup: Signup) -> MobileApp:
    signup()
    workspace = db.session.scalar(db.select(Workspace))
    assert workspace is not None
    connection = connect_google_play(
        get_db_session(),
        workspace.id,
        {
            "access_token": "access-secret",
            "refresh_token": "refresh-secret",
            "expires_at": 4_000_000_000,
            "scope": "openid email https://www.googleapis.com/auth/androidpublisher",
            "userinfo": {
                "sub": "account-123",
                "email": "owner@example.com",
                "email_verified": True,
            },
        },
        credential_cipher_from_config(app.config),
    )
    mobile_app = MobileApp()
    mobile_app.id = uuid4()
    mobile_app.workspace_id = workspace.id
    mobile_app.provider_connection_id = connection.id
    mobile_app.provider = ProviderType.GOOGLE_PLAY.value
    mobile_app.package_name = "com.example.polling"
    mobile_app.display_name = "Polling"
    mobile_app.status = AppStatus.CONNECTED.value
    mobile_app.poll_frequency_minutes = 60
    mobile_app.next_poll_at = None
    db.session.add(mobile_app)
    db.session.commit()
    return mobile_app


def test_due_app_claim_is_exclusive_until_lease_expires(app: Flask, signup: Signup) -> None:
    with app.app_context():
        mobile_app = _connected_app(app, signup)
        repository = AppRepository(get_db_session())
        now = datetime(2026, 9, 10, 10, tzinfo=UTC)

        first = repository.claim_due(now, limit=10, lease_duration=timedelta(minutes=15))
        second = repository.claim_due(now, limit=10, lease_duration=timedelta(minutes=15))
        reclaimed = repository.claim_due(
            now + timedelta(minutes=16), limit=10, lease_duration=timedelta(minutes=15)
        )

        assert [claim.app_id for claim in first] == [mobile_app.id]
        assert second == []
        assert [claim.app_id for claim in reclaimed] == [mobile_app.id]
        assert reclaimed[0].lease_token != first[0].lease_token

        stale_client = PagedReviewsClient("Must not be fetched")
        stale = poll_google_play_app(
            get_db_session(),
            mobile_app.id,
            first[0].lease_token,
            credential_cipher_from_config(app.config),
            stale_client,
            StaticTokenRefresher(),
            now=now + timedelta(minutes=16),
        )
        assert stale.status == "stale"
        assert stale_client.page_tokens == []


def test_poll_persists_dedupes_and_detects_meaningful_edits(app: Flask, signup: Signup) -> None:
    with app.app_context():
        mobile_app = _connected_app(app, signup)
        session = get_db_session()
        repository = AppRepository(session)
        now = datetime.now(UTC)
        first_claim = repository.claim_due(now, limit=10, lease_duration=timedelta(minutes=15))[0]
        first_client = PagedReviewsClient("Title\tExcellent")

        first = poll_google_play_app(
            session,
            mobile_app.id,
            first_claim.lease_token,
            credential_cipher_from_config(app.config),
            first_client,
            StaticTokenRefresher(),
            now=now,
        )

        assert (first.created, first.updated, first.unchanged) == (2, 0, 0)
        assert first_client.page_tokens == [None, "page-2"]
        assert len(list(session.scalars(db.select(Review)))) == 2
        assert len(list(session.scalars(db.select(NotificationEvent)))) == 2

        stored_app = session.get(MobileApp, mobile_app.id)
        assert stored_app is not None
        stored_app.next_poll_at = now
        session.commit()
        unchanged_claim = repository.claim_due(
            now + timedelta(seconds=1), limit=10, lease_duration=timedelta(minutes=15)
        )[0]
        unchanged = poll_google_play_app(
            session,
            mobile_app.id,
            unchanged_claim.lease_token,
            credential_cipher_from_config(app.config),
            PagedReviewsClient("Title\tExcellent", timestamp=1_700_000_100),
            StaticTokenRefresher(),
            now=now + timedelta(seconds=1),
        )

        assert (unchanged.created, unchanged.updated, unchanged.unchanged) == (0, 0, 2)
        assert len(list(session.scalars(db.select(NotificationEvent)))) == 2

        stored_app.next_poll_at = now
        session.commit()
        edit_claim = repository.claim_due(
            now + timedelta(seconds=2), limit=10, lease_duration=timedelta(minutes=15)
        )[0]
        edited = poll_google_play_app(
            session,
            mobile_app.id,
            edit_claim.lease_token,
            credential_cipher_from_config(app.config),
            PagedReviewsClient("Title\tNow even better", timestamp=1_700_000_200),
            StaticTokenRefresher(),
            now=now + timedelta(seconds=2),
        )

        assert (edited.created, edited.updated, edited.unchanged) == (0, 1, 1)
        assert len(list(session.scalars(db.select(NotificationEvent)))) == 3
        review = session.scalar(db.select(Review).where(Review.external_id == "review-1"))
        assert review is not None
        assert review.body == "Now even better"


def test_poll_creates_durable_deliveries_for_connected_telegram(app: Flask, signup: Signup) -> None:
    with app.app_context():
        mobile_app = _connected_app(app, signup)
        workspace = db.session.get(Workspace, mobile_app.workspace_id)
        assert workspace is not None
        issue = issue_telegram_connect_code(get_db_session(), workspace.id, "secret")
        update = TelegramUpdate.model_validate(
            {
                "update_id": 800,
                "message": {
                    "message_id": 1,
                    "text": f"/connect {issue.code}",
                    "chat": {"id": 12345, "type": "private", "first_name": "Owner"},
                },
            }
        )
        connect_telegram_from_update(
            get_db_session(),
            update,
            "secret",
            credential_cipher_from_config(app.config),
        )
        confirmation = db.session.scalar(db.select(Delivery).where(Delivery.event_id.is_(None)))
        assert confirmation is not None
        db.session.delete(confirmation)
        db.session.commit()
        now = datetime.now(UTC)
        claim = AppRepository(get_db_session()).claim_due(
            now, limit=10, lease_duration=timedelta(minutes=15)
        )[0]

        result = poll_google_play_app(
            get_db_session(),
            mobile_app.id,
            claim.lease_token,
            credential_cipher_from_config(app.config),
            PagedReviewsClient("Title\tDelivered review"),
            StaticTokenRefresher(),
            now=now,
        )

        deliveries = list(db.session.scalars(db.select(Delivery)))
        assert result.created == 2
        assert len(deliveries) == 2
        assert all(delivery.event_id is not None for delivery in deliveries)
        assert all(delivery.status == "queued" for delivery in deliveries)

        delivery_claims = DeliveryRepository(get_db_session()).claim_due(
            now, limit=10, lease_duration=timedelta(minutes=5)
        )
        messages = [
            prepare_claimed_delivery(
                get_db_session(),
                delivery_claim.delivery_id,
                delivery_claim.lease_token,
                credential_cipher_from_config(app.config),
                now=now,
            )
            for delivery_claim in delivery_claims
        ]
        review_cards = [message.review_card for message in messages if message is not None]
        assert all(review_card is not None for review_card in review_cards)
        assert any(
            review_card is not None
            and review_card.title == "Title"
            and review_card.body == "Delivered review"
            and review_card.author_name == "Reviewer"
            and review_card.review_date == "Nov 14, 2023"
            for review_card in review_cards
        )


def test_transient_failure_keeps_claim_for_retry_then_releases_it(
    app: Flask, signup: Signup
) -> None:
    with app.app_context():
        mobile_app = _connected_app(app, signup)
        session = get_db_session()
        now = datetime.now(UTC)
        claim = AppRepository(session).claim_due(
            now, limit=10, lease_duration=timedelta(minutes=15)
        )[0]
        error = TransientProviderError("secret upstream detail", code="provider_timeout")

        assert record_transient_poll_failure(
            session,
            mobile_app.id,
            claim.lease_token,
            error,
            now=now,
            retry_in=timedelta(minutes=1),
        )
        stored_app = session.get(MobileApp, mobile_app.id)
        connection = session.get(ProviderConnection, mobile_app.provider_connection_id)
        assert stored_app is not None and connection is not None
        assert stored_app.status == AppStatus.RETRYING.value
        assert stored_app.poll_lease_token == claim.lease_token
        assert connection.status == ConnectionStatus.RETRYING.value
        assert connection.last_error_code == "provider_timeout"
        assert "secret" not in (connection.last_error_message or "")

        assert record_transient_poll_failure(
            session,
            mobile_app.id,
            claim.lease_token,
            error,
            now=now,
            retry_in=None,
        )
        assert stored_app.poll_lease_token is None
        assert stored_app.next_poll_at is not None


def test_permission_failure_stops_polling_and_exposes_sanitized_health(
    app: Flask, signup: Signup
) -> None:
    with app.app_context():
        mobile_app = _connected_app(app, signup)
        session = get_db_session()
        now = datetime.now(UTC)
        claim = AppRepository(session).claim_due(
            now, limit=10, lease_duration=timedelta(minutes=15)
        )[0]
        error = ConnectionNeedsAttentionError(
            "upstream payload that must not be stored", code="package_access_denied"
        )

        assert record_attention_required(session, mobile_app.id, claim.lease_token, error, now=now)
        stored_app = session.get(MobileApp, mobile_app.id)
        connection = session.get(ProviderConnection, mobile_app.provider_connection_id)
        assert stored_app is not None and connection is not None
        assert stored_app.status == AppStatus.NEEDS_ATTENTION.value
        assert stored_app.poll_lease_token is None
        assert connection.status == ConnectionStatus.NEEDS_ATTENTION.value
        assert connection.last_error_code == "package_access_denied"
        assert "upstream payload" not in (connection.last_error_message or "")
        assert (
            AppRepository(session).claim_due(
                now + timedelta(days=1), limit=10, lease_duration=timedelta(minutes=15)
            )
            == []
        )


def test_polling_delivers_created_and_edited_reviews_to_email_and_webhook(
    app: Flask, signup: Signup, monkeypatch: MonkeyPatch
) -> None:
    emails: list[EmailMessage] = []
    webhooks: list[WebhookMessage] = []

    class CaptureEmail(EmailClient):
        def send(self, message: EmailMessage) -> DeliveryResult:
            emails.append(message)
            return DeliveryResult("mail-123")

    class CaptureWebhook(WebhookClient):
        def send(self, message: WebhookMessage) -> DeliveryResult:
            webhooks.append(message)
            return DeliveryResult("accepted")

    with app.app_context():
        mobile_app = _connected_app(app, signup)
        session = get_db_session()
        cipher = credential_cipher_from_config(app.config)
        issue = connect_email(
            session,
            mobile_app.workspace_id,
            "reviews@example.com",
            cipher,
            cast(str, app.config["SECRET_KEY"]),
        )
        secret = connect_webhook(
            session, mobile_app.workspace_id, "https://example.com/hook", cipher
        )
        set_email_client(app, CaptureEmail("key", "sender@example.com"))
        set_webhook_client(app, CaptureWebhook())
        now = datetime.now(UTC)
        claim = AppRepository(session).claim_due(
            now, limit=1, lease_duration=timedelta(minutes=15)
        )[0]
        first = poll_google_play_app(
            session,
            mobile_app.id,
            claim.lease_token,
            cipher,
            PagedReviewsClient("Original <script>review</script>"),
            StaticTokenRefresher(),
            now=now,
        )
        assert first.created == 2
        # The pending address receives only its verification message.
        claims = DeliveryRepository(session).claim_due(
            now + timedelta(seconds=1), limit=10, lease_duration=timedelta(minutes=5)
        )
        assert len(claims) == 3
        for delivery_claim in claims:
            assert cast(Any, deliver_external).run(
                str(delivery_claim.delivery_id), str(delivery_claim.lease_token)
            ) == {"status": "delivered"}
        assert len(emails) == 1 and issue.code in emails[0].text
        assert len(webhooks) == 2
        verify_destination_email(
            session, mobile_app.workspace_id, issue.code, cast(str, app.config["SECRET_KEY"])
        )
        mobile_app.next_poll_at = now
        session.commit()
        claim = AppRepository(session).claim_due(
            now + timedelta(seconds=2), limit=1, lease_duration=timedelta(minutes=15)
        )[0]
        second = poll_google_play_app(
            session,
            mobile_app.id,
            claim.lease_token,
            cipher,
            PagedReviewsClient("Edited <script>review</script>", 1_700_000_100),
            StaticTokenRefresher(),
            now=now + timedelta(seconds=2),
        )
        assert second.updated == 1 and second.unchanged == 1
        from app.tasks import delivery as delivery_tasks

        monkeypatch.setattr(delivery_tasks, "utc_now", lambda: now + timedelta(seconds=3))
        claims = DeliveryRepository(session).claim_due(
            now + timedelta(seconds=3), limit=10, lease_duration=timedelta(minutes=5)
        )
        assert len(claims) == 2
        for delivery_claim in claims:
            assert cast(Any, deliver_external).run(
                str(delivery_claim.delivery_id), str(delivery_claim.lease_token)
            ) == {"status": "delivered"}
        assert len(emails) == 2 and "Edited <script>review</script>" in emails[-1].text
        assert len(webhooks) == 3 and webhooks[-1].signing_secret == secret
        payload = json.loads(webhooks[-1].body)
        assert payload["event"] == "review.updated"
        assert payload["data"]["review"]["body"] == "Edited <script>review</script>"
        assert payload["data"]["app"]["package_name"] == "com.example.polling"
        history = DeliveryRepository(session).list_for_workspace(mobile_app.workspace_id)
        assert len(history) == 5 and all(delivery.status == "delivered" for delivery in history)


def test_polling_delivers_new_and_edited_event_snapshots_as_automatic_cards(
    app: Flask, signup: Signup, card_png: bytes, monkeypatch: MonkeyPatch
) -> None:
    cards: list[ReviewCardData] = []
    paths: list[str] = []

    class Renderer:
        def render_png(self, card: ReviewCardData) -> bytes:
            cards.append(card)
            return card_png

    def handler(request: httpx.Request) -> httpx.Response:
        paths.append(request.url.path)
        assert b"New Google Play review" not in request.content
        return httpx.Response(200, json={"ok": True, "result": {"message_id": len(paths)}})

    with app.app_context():
        mobile_app = _connected_app(app, signup)
        session = get_db_session()
        cipher = credential_cipher_from_config(app.config)
        issue = issue_telegram_connect_code(session, mobile_app.workspace_id, "secret")
        connect_telegram_from_update(
            session,
            TelegramUpdate.model_validate(
                {
                    "update_id": 1,
                    "message": {
                        "message_id": 1,
                        "text": f"/connect {issue.code}",
                        "chat": {"id": 123, "type": "private"},
                    },
                }
            ),
            "secret",
            cipher,
        )
        confirmation = session.scalar(db.select(Delivery))
        assert confirmation is not None
        session.delete(confirmation)
        session.commit()
        now = datetime.now(UTC)
        for step, text in enumerate(("Title\tOriginal\n" + "字" * 500, "Title\tEdited review")):
            mobile_app.next_poll_at = now
            session.commit()
            claim = AppRepository(session).claim_due(
                now + timedelta(seconds=step), limit=1, lease_duration=timedelta(minutes=15)
            )[0]
            poll_google_play_app(
                session,
                mobile_app.id,
                claim.lease_token,
                cipher,
                PagedReviewsClient(text, 1_700_000_000 + step * 86400),
                StaticTokenRefresher(),
                now=now + timedelta(seconds=step),
            )
        set_review_card_renderer(app, Renderer())
        set_telegram_client(
            app,
            TelegramClient(
                "unused",
                httpx.Client(
                    base_url="https://api.telegram.test", transport=httpx.MockTransport(handler)
                ),
            ),
        )
        from app.tasks import delivery as delivery_tasks

        monkeypatch.setattr(delivery_tasks, "utc_now", lambda: now + timedelta(seconds=3))
        claims = DeliveryRepository(session).claim_due(
            now + timedelta(seconds=3), limit=10, lease_duration=timedelta(minutes=5)
        )
        assert len(claims) == 3
        for delivery_claim in claims:
            assert cast(Any, deliver_telegram).run(
                str(delivery_claim.delivery_id), str(delivery_claim.lease_token)
            ) == {"status": "delivered"}
        assert paths == ["/sendPhoto"] * 3
        assert any(card.body == "Original\n" + "字" * 500 and not card.is_edited for card in cards)
        edited = [card for card in cards if card.is_edited]
        assert len(edited) == 1 and edited[0].body == "Edited review"
        assert edited[0].review_date == "Nov 15, 2023"
        history = DeliveryRepository(session).list_for_workspace(mobile_app.workspace_id)
        assert all(row.status == "delivered" and row.presentation == "card" for row in history)
        assert DeliveryRepository(session).list_for_workspace(uuid4()) == []
