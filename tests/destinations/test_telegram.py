import json
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any, cast
from uuid import uuid4

import httpx
import pytest
from flask import Flask, render_template_string
from flask.testing import FlaskClient
from pytest import MonkeyPatch
from werkzeug.test import TestResponse

from app.apps.domain import AppStatus
from app.apps.models import MobileApp
from app.auth.models import User
from app.destinations.domain import DeliveryClaim, DeliveryStatus, TelegramConnectResult
from app.destinations.errors import (
    DestinationImageRejectedError,
    DestinationNeedsAttentionError,
    DestinationRateLimitedError,
    PermanentDestinationError,
    TransientDestinationError,
)
from app.destinations.models import AppDestinationRule, Delivery, Destination, TelegramConnectCode
from app.destinations.repository import DeliveryRepository
from app.destinations.schemas import TelegramUpdate
from app.destinations.service import (
    build_review_card,
    connect_telegram_from_update,
    decrypt_telegram_config,
    disconnect_telegram,
    issue_telegram_connect_code,
    prepare_claimed_delivery,
    record_delivery_success,
)
from app.destinations.telegram import TelegramClient, set_telegram_client
from app.extensions import db, get_db_session
from app.providers.domain import ProviderType
from app.providers.service import connect_google_play, credential_cipher_from_config
from app.rendering.domain import CardFallbackReason, ReviewCardData
from app.rendering.review_card import ReviewCardRenderError, set_review_card_renderer
from app.reviews.models import NotificationEvent
from app.tasks.delivery import deliver_telegram
from app.workspaces.models import Workspace

Signup = Callable[..., TestResponse]


@pytest.mark.parametrize("provider", ["telegram", "slack", "discord", "email", "webhook"])
def test_destination_icon_assets_are_mapped(app: Flask, provider: str) -> None:
    with app.test_request_context():
        rendered = render_template_string(
            "{% from 'destinations/_icons.html' import destination_icon %}"
            "{{ destination_icon(provider) }}",
            provider=provider,
        )

    assert f'/static/images/destinations/{provider}.svg"' in rendered


def _verified_workspace(app: Flask, signup: Signup) -> Workspace:
    signup()
    user = db.session.scalar(db.select(User))
    workspace = db.session.scalar(db.select(Workspace))
    assert user is not None and workspace is not None
    user.email_verified_at = datetime.now(UTC)
    db.session.commit()
    return workspace


def _add_app(app: Flask, workspace: Workspace) -> MobileApp:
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
    mobile_app.package_name = "com.example.telegram"
    mobile_app.display_name = "Telegram Test App"
    mobile_app.status = AppStatus.CONNECTED.value
    db.session.add(mobile_app)
    db.session.commit()
    return mobile_app


def _update(code: str, update_id: int = 100) -> TelegramUpdate:
    return TelegramUpdate.model_validate(
        {
            "update_id": update_id,
            "message": {
                "message_id": 10,
                "text": f"/connect {code}",
                "chat": {"id": -1001234567890, "type": "supergroup", "title": "App Team"},
            },
        }
    )


def test_connect_code_binds_encrypted_chat_and_creates_default_rule(
    app: Flask, signup: Signup
) -> None:
    with app.app_context():
        workspace = _verified_workspace(app, signup)
        mobile_app = _add_app(app, workspace)
        issue = issue_telegram_connect_code(get_db_session(), workspace.id, "signing-secret")
        cipher = credential_cipher_from_config(app.config)

        result = connect_telegram_from_update(
            get_db_session(), _update(issue.code), "signing-secret", cipher
        )

        assert result == TelegramConnectResult.CONNECTED
        destination = db.session.scalar(db.select(Destination))
        assert destination is not None
        assert destination.label == "App Team"
        assert destination.review_card_enabled is False
        assert destination.encrypted_config is not None
        assert b"-1001234567890" not in destination.encrypted_config
        assert decrypt_telegram_config(destination, cipher).chat_id == "-1001234567890"
        assert db.session.scalar(db.select(TelegramConnectCode)) is None
        rule = db.session.scalar(db.select(AppDestinationRule))
        assert rule is not None
        assert rule.app_id == mobile_app.id
        assert rule.enabled is True
        delivery = db.session.scalar(db.select(Delivery))
        assert delivery is not None
        assert delivery.event_id is None
        assert delivery.status == DeliveryStatus.QUEUED.value
        assert (
            connect_telegram_from_update(
                get_db_session(), _update(issue.code), "signing-secret", cipher
            )
            == TelegramConnectResult.DUPLICATE
        )


def test_delivery_claim_sends_test_and_records_provider_message_id(
    app: Flask, signup: Signup
) -> None:
    with app.app_context():
        workspace = _verified_workspace(app, signup)
        issue = issue_telegram_connect_code(get_db_session(), workspace.id, "secret")
        cipher = credential_cipher_from_config(app.config)
        connect_telegram_from_update(get_db_session(), _update(issue.code), "secret", cipher)
        now = datetime.now(UTC)
        claim = DeliveryRepository(get_db_session()).claim_due(
            now, limit=10, lease_duration=timedelta(minutes=5)
        )[0]

        message = prepare_claimed_delivery(
            get_db_session(), claim.delivery_id, claim.lease_token, cipher, now=now
        )

        assert message is not None
        assert message.chat_id == "-1001234567890"
        assert message.review_card is not None
        assert message.review_card.is_test
        assert message.text == (
            "New Google Play review\n"
            "Example App\n"
            "★★★★★ · Alex Morgan\n"
            "2.4.1 · en-US\n\n"
            "Really useful update\n\n"
            "The latest version feels faster, and notifications make it much easier "
            "to keep up with feedback.\n\n"
            "Test notification from ReviewCourier — no real review was used."
        )
        assert record_delivery_success(
            get_db_session(),
            claim.delivery_id,
            claim.lease_token,
            "42",
            now=now,
        )
        delivery = db.session.get(Delivery, claim.delivery_id)
        assert delivery is not None
        assert delivery.status == DeliveryStatus.DELIVERED.value
        assert delivery.provider_message_id == "42"


def test_delivery_task_calls_telegram_and_completes_claim(
    app: Flask, signup: Signup, card_png: bytes
) -> None:
    requested_paths: list[str] = []

    class StubRenderer:
        def render_png(self, card: ReviewCardData) -> bytes:
            assert card.is_test
            return card_png

    def handler(request: httpx.Request) -> httpx.Response:
        requested_paths.append(request.url.path)
        assert request.headers["content-type"].startswith("multipart/form-data; boundary=")
        assert b"reviewcourier-review.png" in request.content
        assert b"New Google Play review" not in request.content
        assert b'name="caption"\r\n\r\n\r\n' in request.content
        return httpx.Response(200, json={"ok": True, "result": {"message_id": 88}})

    with app.app_context():
        workspace = _verified_workspace(app, signup)
        issue = issue_telegram_connect_code(get_db_session(), workspace.id, "secret")
        cipher = credential_cipher_from_config(app.config)
        connect_telegram_from_update(get_db_session(), _update(issue.code), "secret", cipher)
        claim = DeliveryRepository(get_db_session()).claim_due(
            datetime.now(UTC), limit=1, lease_duration=timedelta(minutes=5)
        )[0]
        client = TelegramClient(
            "unused",
            httpx.Client(
                base_url="https://api.telegram.test",
                transport=httpx.MockTransport(handler),
            ),
        )
        set_telegram_client(app, client)
        set_review_card_renderer(app, StubRenderer())

        result = cast(Any, deliver_telegram).run(str(claim.delivery_id), str(claim.lease_token))

        assert result == {"status": "delivered"}
        delivery = db.session.get(Delivery, claim.delivery_id)
        assert delivery is not None
        assert delivery.status == DeliveryStatus.DELIVERED.value
        assert delivery.provider_message_id == "88"
        assert delivery.presentation == "card"
        assert delivery.fallback_reason is None
        assert requested_paths == ["/sendPhoto"]


def test_delivery_task_falls_back_to_searchable_text_when_rendering_fails(
    app: Flask, signup: Signup
) -> None:
    captured: dict[str, object] = {}

    class FailingRenderer:
        def render_png(self, card: ReviewCardData) -> bytes:
            assert card.is_test
            raise ReviewCardRenderError("renderer unavailable")

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/sendMessage"
        captured.update(cast(dict[str, object], json.loads(request.content)))
        return httpx.Response(200, json={"ok": True, "result": {"message_id": 89}})

    with app.app_context():
        workspace = _verified_workspace(app, signup)
        issue = issue_telegram_connect_code(get_db_session(), workspace.id, "secret")
        cipher = credential_cipher_from_config(app.config)
        connect_telegram_from_update(get_db_session(), _update(issue.code), "secret", cipher)
        claim = DeliveryRepository(get_db_session()).claim_due(
            datetime.now(UTC), limit=1, lease_duration=timedelta(minutes=5)
        )[0]
        set_telegram_client(
            app,
            TelegramClient(
                "unused",
                httpx.Client(
                    base_url="https://api.telegram.test",
                    transport=httpx.MockTransport(handler),
                ),
            ),
        )
        set_review_card_renderer(app, FailingRenderer())

        result = cast(Any, deliver_telegram).run(str(claim.delivery_id), str(claim.lease_token))

        assert result == {"status": "delivered"}
        delivery = db.session.get(Delivery, claim.delivery_id)
        assert delivery is not None
        assert delivery.presentation == "text_fallback"
        assert delivery.fallback_reason == "render_failed"
        assert captured["text"] == (
            "New Google Play review\n"
            "Example App\n"
            "★★★★★ · Alex Morgan\n"
            "2.4.1 · en-US\n\n"
            "Really useful update\n\n"
            "The latest version feels faster, and notifications make it much easier "
            "to keep up with feedback.\n\n"
            "Test notification from ReviewCourier — no real review was used."
        )


def test_telegram_cards_are_automatic_without_a_settings_toggle(
    app: Flask, client: FlaskClient, signup: Signup
) -> None:
    with app.app_context():
        workspace = _verified_workspace(app, signup)
        issue = issue_telegram_connect_code(get_db_session(), workspace.id, "secret")
        connect_telegram_from_update(
            get_db_session(),
            _update(issue.code),
            "secret",
            credential_cipher_from_config(app.config),
        )
    response = client.get("/dashboard/destinations")
    assert response.status_code == 200
    assert "Reviews arrive as card images" in response.text
    assert "Enable cards" not in response.text
    assert "Disable cards" not in response.text
    assert client.post("/dashboard/destinations/telegram/review-card").status_code == 404


def test_disconnect_wipes_config_and_cancels_pending_delivery(app: Flask, signup: Signup) -> None:
    with app.app_context():
        workspace = _verified_workspace(app, signup)
        issue = issue_telegram_connect_code(get_db_session(), workspace.id, "secret")
        cipher = credential_cipher_from_config(app.config)
        connect_telegram_from_update(get_db_session(), _update(issue.code), "secret", cipher)

        assert disconnect_telegram(get_db_session(), workspace.id)

        destination = db.session.scalar(db.select(Destination))
        delivery = db.session.scalar(db.select(Delivery))
        assert destination is not None and delivery is not None
        assert destination.status == "disconnected"
        assert destination.encrypted_config is None
        assert delivery.status == DeliveryStatus.FAILED.value
        assert delivery.error_code == "destination_disconnected"


def test_webhook_requires_secret_and_rejects_malformed_update(
    app: Flask, client: FlaskClient
) -> None:
    app.config["TELEGRAM_WEBHOOK_SECRET"] = "expected-secret"
    assert client.post("/webhooks/telegram", json={"update_id": 1}).status_code == 403
    response = client.post(
        "/webhooks/telegram",
        json={"unexpected": True},
        headers={"X-Telegram-Bot-Api-Secret-Token": "expected-secret"},
    )
    assert response.status_code == 400


def test_authenticated_webhook_consumes_code_once(
    app: Flask, client: FlaskClient, signup: Signup, monkeypatch: MonkeyPatch
) -> None:
    app.config["TELEGRAM_BOT_TOKEN"] = "123456:test-token"
    app.config["TELEGRAM_BOT_USERNAME"] = "reviewcourier_test_bot"
    app.config["TELEGRAM_WEBHOOK_SECRET"] = "expected-secret"
    with app.app_context():
        workspace = _verified_workspace(app, signup)
        issue = issue_telegram_connect_code(get_db_session(), workspace.id, "test-only-secret-key")

    from app.tasks import delivery as delivery_tasks

    monkeypatch.setattr(delivery_tasks.schedule_due_deliveries, "apply_async", lambda: None)
    payload = _update(issue.code, update_id=901).model_dump(mode="json")
    headers = {"X-Telegram-Bot-Api-Secret-Token": "expected-secret"}

    assert client.post("/webhooks/telegram", json=payload, headers=headers).status_code == 204
    assert client.post("/webhooks/telegram", json=payload, headers=headers).status_code == 204
    with app.app_context():
        assert db.session.scalar(db.select(db.func.count(Destination.id))) == 1
        assert db.session.scalar(db.select(db.func.count(Delivery.id))) == 1


def test_destination_pages_identify_provider_with_icon(
    app: Flask, client: FlaskClient, signup: Signup
) -> None:
    with app.app_context():
        workspace = _verified_workspace(app, signup)
        issue = issue_telegram_connect_code(get_db_session(), workspace.id, "secret")
        connect_telegram_from_update(
            get_db_session(),
            _update(issue.code),
            "secret",
            credential_cipher_from_config(app.config),
        )

    destinations_page = client.get("/dashboard/destinations")
    deliveries_page = client.get("/dashboard/deliveries")

    assert destinations_page.status_code == 200
    assert deliveries_page.status_code == 200
    assert 'src="/static/images/destinations/telegram.svg" alt="Telegram"' in (
        destinations_page.text
    )
    assert 'src="/static/images/destinations/telegram.svg" alt="Telegram"' in (deliveries_page.text)
    assert "App Team" in destinations_page.text
    assert "App Team" in deliveries_page.text


def test_webhook_guides_connect_command_without_a_code(app: Flask, client: FlaskClient) -> None:
    app.config["TELEGRAM_WEBHOOK_SECRET"] = "expected-secret"
    payload = {
        "update_id": 902,
        "message": {
            "message_id": 11,
            "text": "/connect",
            "chat": {"id": 123456789, "type": "private", "first_name": "Owner"},
        },
    }

    response = client.post(
        "/webhooks/telegram",
        json=payload,
        headers={"X-Telegram-Bot-Api-Secret-Token": "expected-secret"},
    )

    assert response.status_code == 200
    assert response.json == {
        "method": "sendMessage",
        "chat_id": 123456789,
        "text": (
            "Generate a new one-time code in ReviewCourier under "
            "Dashboard → Destinations, then send /connect CODE. "
            "Codes expire after 15 minutes and work once."
        ),
        "link_preview_options": {"is_disabled": True},
    }


def test_telegram_client_sends_plain_text_without_parse_mode() -> None:
    captured: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        payload = cast(dict[str, object], json.loads(request.content))
        captured.update(payload)
        return httpx.Response(200, json={"ok": True, "result": {"message_id": 77}})

    client = TelegramClient(
        "unused",
        httpx.Client(base_url="https://api.telegram.test", transport=httpx.MockTransport(handler)),
    )
    result = client.send_message("123", "<b>@everyone</b>")

    assert result.provider_message_id == "77"
    assert captured["text"] == "<b>@everyone</b>"
    assert "parse_mode" not in captured
    assert captured["link_preview_options"] == {"is_disabled": True}


def test_telegram_client_rejects_invalid_photo_without_request() -> None:
    client = TelegramClient(
        "unused",
        httpx.Client(
            base_url="https://api.telegram.test",
            transport=httpx.MockTransport(
                lambda _request: pytest.fail("Invalid photos must not be uploaded.")
            ),
        ),
    )

    with pytest.raises(PermanentDestinationError) as caught:
        client.send_photo("123", b"not-a-png")

    assert caught.value.code == "telegram_invalid_photo"


def test_telegram_client_configures_webhook_and_command_menu() -> None:
    captured: list[tuple[str, dict[str, object]]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append((request.url.path, cast(dict[str, object], json.loads(request.content))))
        return httpx.Response(200, json={"ok": True, "result": True})

    client = TelegramClient(
        "unused",
        httpx.Client(base_url="https://api.telegram.test", transport=httpx.MockTransport(handler)),
    )

    client.configure_bot("https://reviews.example.com/webhooks/telegram", "webhook-secret")

    assert captured == [
        (
            "/setWebhook",
            {
                "url": "https://reviews.example.com/webhooks/telegram",
                "secret_token": "webhook-secret",
                "allowed_updates": ["message", "channel_post"],
            },
        ),
        (
            "/setMyCommands",
            {
                "commands": [
                    {
                        "command": "connect",
                        "description": "Connect this chat using a one-time dashboard code",
                    }
                ]
            },
        ),
    ]


def test_telegram_configure_cli_registers_webhook_and_menu(app: Flask) -> None:
    captured: list[tuple[str, dict[str, object]]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append((request.url.path, cast(dict[str, object], json.loads(request.content))))
        return httpx.Response(200, json={"ok": True, "result": True})

    app.config["PUBLIC_BASE_URL"] = "https://reviews.example.com"
    app.config["TELEGRAM_BOT_TOKEN"] = "123456:test-token"
    app.config["TELEGRAM_WEBHOOK_SECRET"] = "webhook-secret"
    set_telegram_client(
        app,
        TelegramClient(
            "unused",
            httpx.Client(
                base_url="https://api.telegram.test", transport=httpx.MockTransport(handler)
            ),
        ),
    )

    result = app.test_cli_runner().invoke(args=["telegram", "configure"])

    assert result.exit_code == 0
    assert result.output == "Telegram webhook and command menu configured.\n"
    assert [path for path, _payload in captured] == ["/setWebhook", "/setMyCommands"]


def test_telegram_client_maps_rate_limit_and_access_errors() -> None:
    rate_limited = TelegramClient(
        "unused",
        httpx.Client(
            base_url="https://api.telegram.test",
            transport=httpx.MockTransport(
                lambda _request: httpx.Response(
                    429,
                    json={"ok": False, "parameters": {"retry_after": 12}},
                )
            ),
        ),
    )
    with pytest.raises(DestinationRateLimitedError) as caught:
        rate_limited.send_message("123", "test")
    assert caught.value.retry_after_seconds == 12

    denied = TelegramClient(
        "unused",
        httpx.Client(
            base_url="https://api.telegram.test",
            transport=httpx.MockTransport(lambda _request: httpx.Response(403)),
        ),
    )
    with pytest.raises(DestinationNeedsAttentionError) as caught:
        denied.send_message("123", "test")
    assert caught.value.code == "telegram_access_denied"


def _connect_test_claim(app: Flask, signup: Signup) -> DeliveryClaim:
    workspace = _verified_workspace(app, signup)
    issue = issue_telegram_connect_code(get_db_session(), workspace.id, "secret")
    connect_telegram_from_update(
        get_db_session(), _update(issue.code), "secret", credential_cipher_from_config(app.config)
    )
    return DeliveryRepository(get_db_session()).claim_due(
        datetime.now(UTC), limit=1, lease_duration=timedelta(minutes=5)
    )[0]


@pytest.mark.parametrize("reason", list(CardFallbackReason)[:5])
def test_render_failure_records_sanitized_reason_and_one_text_message(
    app: Flask, client: FlaskClient, signup: Signup, reason: CardFallbackReason
) -> None:
    sent: list[httpx.Request] = []

    class FailingRenderer:
        def render_png(self, card: ReviewCardData) -> bytes:
            raise ReviewCardRenderError("sensitive upstream details", reason=reason)

    def handler(request: httpx.Request) -> httpx.Response:
        sent.append(request)
        assert request.url.path == "/sendMessage"
        return httpx.Response(200, json={"ok": True, "result": {"message_id": 1}})

    with app.app_context():
        claim = _connect_test_claim(app, signup)
        set_review_card_renderer(app, FailingRenderer())
        set_telegram_client(
            app,
            TelegramClient(
                "unused",
                httpx.Client(
                    base_url="https://api.telegram.test", transport=httpx.MockTransport(handler)
                ),
            ),
        )
        assert cast(Any, deliver_telegram).run(str(claim.delivery_id), str(claim.lease_token)) == {
            "status": "delivered"
        }
        assert cast(Any, deliver_telegram).run(str(claim.delivery_id), str(claim.lease_token)) == {
            "status": "stale"
        }
        delivery = db.session.get(Delivery, claim.delivery_id)
        assert delivery is not None and delivery.status == "delivered"
        assert delivery.presentation == "text_fallback" and delivery.fallback_reason == reason
        assert delivery.destination.status == "connected"
        assert len(sent) == 1
    history = client.get("/dashboard/deliveries")
    assert (
        "Text fallback" in history.text
        and reason.value.replace("_", " ").capitalize() in history.text
    )
    assert "sensitive upstream details" not in history.text


@pytest.mark.parametrize("invalid_png", [False, True])
def test_invalid_or_rejected_photo_falls_back_once_and_preserves_choice_on_retry(
    app: Flask, signup: Signup, card_png: bytes, monkeypatch: MonkeyPatch, invalid_png: bool
) -> None:
    paths: list[str] = []
    renders: list[ReviewCardData] = []

    class Renderer:
        def render_png(self, card: ReviewCardData) -> bytes:
            renders.append(card)
            return b"\x89PNG\r\n\x1a\ncorrupt" if invalid_png else card_png

    def handler(request: httpx.Request) -> httpx.Response:
        paths.append(request.url.path)
        if request.url.path == "/sendPhoto":
            return httpx.Response(
                400, json={"ok": False, "description": "Bad Request: PHOTO_INVALID_DIMENSIONS"}
            )
        if paths.count("/sendMessage") == 1:
            return httpx.Response(503)
        return httpx.Response(200, json={"ok": True, "result": {"message_id": 2}})

    class RetryScheduledError(Exception):
        pass

    def retry(*, exc: Exception, countdown: float) -> None:
        raise RetryScheduledError

    with app.app_context():
        claim = _connect_test_claim(app, signup)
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
        monkeypatch.setattr(deliver_telegram, "retry", retry)
        with pytest.raises(RetryScheduledError):
            cast(Any, deliver_telegram).run(str(claim.delivery_id), str(claim.lease_token))
        delivery = db.session.get(Delivery, claim.delivery_id)
        assert delivery is not None and delivery.status == "retrying"
        assert delivery.fallback_reason == ("invalid_image" if invalid_png else "image_rejected")
        # An early duplicate cannot bypass the persisted retry delay.
        assert cast(Any, deliver_telegram).run(str(claim.delivery_id), str(claim.lease_token)) == {
            "status": "stale"
        }
        from app.tasks import delivery as delivery_tasks

        monkeypatch.setattr(
            delivery_tasks, "utc_now", lambda: delivery.available_at.replace(tzinfo=UTC)
        )
        assert cast(Any, deliver_telegram).run(str(claim.delivery_id), str(claim.lease_token)) == {
            "status": "delivered"
        }
        assert len(renders) == 1
        assert paths == (["/sendMessage"] if invalid_png else ["/sendPhoto", "/sendMessage"]) + [
            "/sendMessage"
        ]


@pytest.mark.parametrize("status", [400, 403, 429, 503])
def test_photo_non_image_errors_keep_existing_failure_and_retry_behavior(
    app: Flask, signup: Signup, card_png: bytes, monkeypatch: MonkeyPatch, status: int
) -> None:
    paths: list[str] = []

    class Renderer:
        def render_png(self, card: ReviewCardData) -> bytes:
            return card_png

    def handler(request: httpx.Request) -> httpx.Response:
        paths.append(request.url.path)
        return httpx.Response(
            status,
            json={
                "ok": False,
                "description": "secret upstream message",
                "parameters": {"retry_after": 12},
            },
        )

    class RetryScheduledError(Exception):
        pass

    def retry(*, exc: Exception, countdown: float) -> None:
        if status == 429:
            assert countdown == 12
        raise RetryScheduledError

    with app.app_context():
        claim = _connect_test_claim(app, signup)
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
        monkeypatch.setattr(deliver_telegram, "retry", retry)
        if status in (429, 503):
            with pytest.raises(RetryScheduledError):
                cast(Any, deliver_telegram).run(str(claim.delivery_id), str(claim.lease_token))
        else:
            assert cast(Any, deliver_telegram).run(
                str(claim.delivery_id), str(claim.lease_token)
            ) == {"status": "failed"}
        delivery = db.session.get(Delivery, claim.delivery_id)
        assert delivery is not None and delivery.fallback_reason is None
        assert delivery.presentation == "card"
        assert "secret" not in (delivery.error_message or "")
        assert paths == ["/sendPhoto"]


def test_duplicate_in_flight_task_and_disconnect_do_no_provider_work(
    app: Flask, signup: Signup
) -> None:
    with app.app_context():
        claim = _connect_test_claim(app, signup)
        cipher = credential_cipher_from_config(app.config)
        now = datetime.now(UTC)
        assert (
            prepare_claimed_delivery(
                get_db_session(), claim.delivery_id, claim.lease_token, cipher, now=now
            )
            is not None
        )
        assert cast(Any, deliver_telegram).run(str(claim.delivery_id), str(claim.lease_token)) == {
            "status": "stale"
        }
        delivery = db.session.get(Delivery, claim.delivery_id)
        assert delivery is not None and delivery.attempt_count == 1
        disconnect_telegram(get_db_session(), delivery.destination.workspace_id)
        assert cast(Any, deliver_telegram).run(str(claim.delivery_id), str(claim.lease_token)) == {
            "status": "stale"
        }


def test_recovery_after_telegram_acceptance_before_success_commit_is_bounded(
    app: Flask, signup: Signup, card_png: bytes, monkeypatch: MonkeyPatch
) -> None:
    sent: list[httpx.Request] = []

    class Renderer:
        def render_png(self, card: ReviewCardData) -> bytes:
            return card_png

    def handler(request: httpx.Request) -> httpx.Response:
        sent.append(request)
        return httpx.Response(200, json={"ok": True, "result": {"message_id": len(sent)}})

    def crash(*args: object, **kwargs: object) -> bool:
        raise RuntimeError("worker lost before commit")

    from app.tasks import delivery as delivery_tasks

    with app.app_context():
        claim = _connect_test_claim(app, signup)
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
        with monkeypatch.context() as patch:
            patch.setattr(delivery_tasks, "record_delivery_success", crash)
            with pytest.raises(RuntimeError, match="worker lost"):
                cast(Any, deliver_telegram).run(str(claim.delivery_id), str(claim.lease_token))
        assert cast(Any, deliver_telegram).run(str(claim.delivery_id), str(claim.lease_token)) == {
            "status": "stale"
        }
        later = datetime.now(UTC) + timedelta(minutes=6)
        reclaimed = DeliveryRepository(get_db_session()).claim_due(
            later, limit=1, lease_duration=timedelta(minutes=5)
        )[0]
        assert reclaimed.lease_token != claim.lease_token
        monkeypatch.setattr(delivery_tasks, "utc_now", lambda: later)
        assert cast(Any, deliver_telegram).run(
            str(reclaimed.delivery_id), str(reclaimed.lease_token)
        ) == {"status": "delivered"}
        delivery = db.session.get(Delivery, claim.delivery_id)
        assert delivery is not None and delivery.attempt_count == 2
        assert delivery.presentation == "card" and len(sent) == 2


@pytest.mark.parametrize(
    "description", ["PHOTO_INVALID_DIMENSIONS", "IMAGE_PROCESS_FAILED", "FILE_TOO_BIG"]
)
def test_explicit_photo_rejections_are_classified_without_raw_provider_details(
    card_png: bytes, description: str
) -> None:
    client = TelegramClient(
        "unused",
        httpx.Client(
            base_url="https://api.telegram.test",
            transport=httpx.MockTransport(
                lambda request: httpx.Response(
                    400, json={"ok": False, "description": "Bad Request: " + description}
                )
            ),
        ),
    )
    with pytest.raises(DestinationImageRejectedError) as caught:
        client.send_photo("123", card_png)
    assert caught.value.code == "telegram_photo_rejected"
    assert description not in str(caught.value)


def test_photo_network_error_retries_without_text_fallback(card_png: bytes) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("private network details", request=request)

    client = TelegramClient(
        "unused",
        httpx.Client(base_url="https://api.telegram.test", transport=httpx.MockTransport(handler)),
    )
    with pytest.raises(TransientDestinationError) as caught:
        client.send_photo("123", card_png)
    assert caught.value.code == "telegram_unreachable"
    assert "private" not in str(caught.value)


def test_complete_card_snapshot_and_one_message_excerpt_preserve_stored_review() -> None:
    from app.destinations.service import _review_message  # pyright: ignore[reportPrivateUsage]

    event = NotificationEvent()
    event.app = MobileApp()
    event.app.display_name = "App"
    event.event_type = "review.updated"
    event.created_at = datetime(2026, 11, 15, tzinfo=UTC)
    event.payload = {
        "title": "Full title\n" + "字" * 490,
        "body": "Line one\n\n" + "🚀" * 9_000,
        "rating": 4,
        "provider_created_at": "2026-09-01T00:00:00Z",
        "provider_updated_at": "2026-11-14T23:45:00Z",
    }
    card = build_review_card(event)
    assert card.title == event.payload["title"]
    assert card.body == event.payload["body"]
    assert card.is_edited and card.review_date == "Nov 14, 2026"
    text = _review_message(event)
    assert len(text.encode("utf-16-le")) <= 4096 * 2
    assert text.endswith("[Review excerpt — full review retained in ReviewCourier.]")
    assert event.payload["body"] == "Line one\n\n" + "🚀" * 9_000
    event.payload = {**event.payload, "provider_updated_at": None}
    assert build_review_card(event).review_date == "Nov 15, 2026"


def test_telegram_recovery_obeys_persisted_attempt_limit(app: Flask, signup: Signup) -> None:
    with app.app_context():
        claim = _connect_test_claim(app, signup)
        delivery = db.session.get(Delivery, claim.delivery_id)
        assert delivery is not None
        delivery.attempt_count = 4
        db.session.commit()
        assert cast(Any, deliver_telegram).run(str(claim.delivery_id), str(claim.lease_token)) == {
            "status": "failed"
        }
        assert delivery.error_code == "delivery_attempt_limit"
        assert delivery.attempt_count == 4
        assert delivery.destination.status == "needs_attention"
