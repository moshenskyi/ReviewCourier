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
from app.destinations.domain import DeliveryStatus, TelegramConnectResult
from app.destinations.errors import (
    DestinationNeedsAttentionError,
    DestinationRateLimitedError,
    PermanentDestinationError,
)
from app.destinations.models import AppDestinationRule, Delivery, Destination, TelegramConnectCode
from app.destinations.repository import DeliveryRepository
from app.destinations.schemas import TelegramUpdate
from app.destinations.service import (
    connect_telegram_from_update,
    decrypt_telegram_config,
    disconnect_telegram,
    issue_telegram_connect_code,
    prepare_claimed_delivery,
    record_delivery_success,
    set_review_card_enabled,
)
from app.destinations.telegram import TelegramClient, set_telegram_client
from app.extensions import db, get_db_session
from app.providers.domain import ProviderType
from app.providers.service import connect_google_play, credential_cipher_from_config
from app.rendering.domain import ReviewCardData
from app.rendering.review_card import ReviewCardRenderError, set_review_card_renderer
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
        set_review_card_enabled(get_db_session(), workspace.id, enabled=True)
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


def test_delivery_task_calls_telegram_and_completes_claim(app: Flask, signup: Signup) -> None:
    requested_paths: list[str] = []

    class StubRenderer:
        def render_png(self, card: ReviewCardData) -> bytes:
            assert card.is_test
            return b"\x89PNG\r\n\x1a\nrendered-card"

    def handler(request: httpx.Request) -> httpx.Response:
        requested_paths.append(request.url.path)
        assert request.headers["content-type"].startswith("multipart/form-data; boundary=")
        assert b"reviewcourier-test.png" in request.content
        assert b"New Google Play review" in request.content
        return httpx.Response(200, json={"ok": True, "result": {"message_id": 88}})

    with app.app_context():
        workspace = _verified_workspace(app, signup)
        issue = issue_telegram_connect_code(get_db_session(), workspace.id, "secret")
        cipher = credential_cipher_from_config(app.config)
        connect_telegram_from_update(get_db_session(), _update(issue.code), "secret", cipher)
        set_review_card_enabled(get_db_session(), workspace.id, enabled=True)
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
        set_review_card_enabled(get_db_session(), workspace.id, enabled=True)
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


def test_review_card_setting_is_tenant_scoped_and_visible(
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
        workspace_id = workspace.id

    response = client.post(
        "/dashboard/destinations/telegram/review-card",
        data={"enabled": "1"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert "Telegram review cards enabled." in response.text
    assert "Disable cards" in response.text
    with app.app_context():
        destination = db.session.scalar(db.select(Destination))
        assert destination is not None
        assert destination.workspace_id == workspace_id
        assert destination.review_card_enabled is True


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
        client.send_photo("123", b"not-a-png", "Test")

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
