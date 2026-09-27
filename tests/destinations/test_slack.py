import json
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any, cast

import httpx
from flask import Flask, Response
from flask.testing import FlaskClient
from pytest import MonkeyPatch
from werkzeug.test import TestResponse

from app.auth.models import User
from app.destinations.domain import DeliveryStatus, DestinationType
from app.destinations.models import Delivery, Destination
from app.destinations.repository import DeliveryRepository
from app.destinations.service import (
    connect_slack,
    decrypt_slack_config,
    disconnect_destination,
    queue_test_delivery,
)
from app.destinations.slack import SlackClient, set_slack_client
from app.destinations.slack_oauth import AuthlibSlackOAuthGateway, set_slack_oauth
from app.extensions import db, get_db_session
from app.providers.service import credential_cipher_from_config
from app.tasks.delivery import deliver_slack
from app.workspaces.models import Workspace

Signup = Callable[..., TestResponse]


def _verified_workspace(signup: Signup) -> Workspace:
    signup()
    user = db.session.scalar(db.select(User))
    workspace = db.session.scalar(db.select(Workspace))
    assert user is not None and workspace is not None
    user.email_verified_at = datetime.now(UTC)
    db.session.commit()
    return workspace


def _grant() -> dict[str, object]:
    return {
        "ok": True,
        "scope": "incoming-webhook",
        "team": {"id": "T123", "name": "Mobile Team"},
        "incoming_webhook": {
            "channel": "#reviews",
            "channel_id": "C123",
            "url": "https://hooks.slack.com/services/T123/B123/secret-value",
        },
    }


def test_connect_encrypts_webhook_and_disconnect_wipes_it(app: Flask, signup: Signup) -> None:
    with app.app_context():
        workspace = _verified_workspace(signup)
        cipher = credential_cipher_from_config(app.config)

        destination = connect_slack(get_db_session(), workspace.id, _grant(), cipher)

        assert destination.label == "Mobile Team · #reviews"
        assert destination.type == "slack"
        assert destination.encrypted_config is not None
        assert b"secret-value" not in destination.encrypted_config
        assert decrypt_slack_config(destination, cipher).channel_id == "C123"
        assert disconnect_destination(get_db_session(), workspace.id, DestinationType.SLACK)
        assert destination.encrypted_config is None
        assert destination.status == "disconnected"


def test_slack_delivery_task_sends_test_and_completes_claim(app: Flask, signup: Signup) -> None:
    captured: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured.update(cast(dict[str, object], json.loads(request.content)))
        assert request.url.host == "hooks.slack.com"
        return httpx.Response(200, text="ok")

    with app.app_context():
        workspace = _verified_workspace(signup)
        connect_slack(
            get_db_session(),
            workspace.id,
            _grant(),
            credential_cipher_from_config(app.config),
        )
        queue_test_delivery(get_db_session(), workspace.id, DestinationType.SLACK)
        claim = DeliveryRepository(get_db_session()).claim_due(
            datetime.now(UTC), limit=1, lease_duration=timedelta(minutes=5)
        )[0]
        set_slack_client(app, SlackClient(httpx.Client(transport=httpx.MockTransport(handler))))

        result = cast(Any, deliver_slack).run(str(claim.delivery_id), str(claim.lease_token))

        assert result == {"status": "delivered"}
        delivery = db.session.get(Delivery, claim.delivery_id)
        assert delivery is not None
        assert delivery.status == DeliveryStatus.DELIVERED.value
        assert delivery.provider_message_id == "accepted"
        assert "Test notification from ReviewCourier" in cast(str, captured["text"])


def test_scheduler_dispatches_slack_task(
    app: Flask, signup: Signup, monkeypatch: MonkeyPatch
) -> None:
    dispatched: list[tuple[str, str]] = []

    def capture_slack(*, args: tuple[str, str]) -> None:
        dispatched.append(args)

    def reject_telegram(**_kwargs: object) -> None:
        raise AssertionError("Slack delivery must not use the Telegram task")

    with app.app_context():
        workspace = _verified_workspace(signup)
        connect_slack(
            get_db_session(),
            workspace.id,
            _grant(),
            credential_cipher_from_config(app.config),
        )
        queue_test_delivery(get_db_session(), workspace.id, DestinationType.SLACK)

        from app.tasks import delivery as delivery_tasks

        monkeypatch.setattr(
            delivery_tasks.deliver_slack,
            "apply_async",
            capture_slack,
        )
        monkeypatch.setattr(
            delivery_tasks.deliver_telegram,
            "apply_async",
            reject_telegram,
        )

        assert cast(Any, delivery_tasks.schedule_due_deliveries).run() == 1

    assert len(dispatched) == 1


def test_slack_client_escapes_control_characters() -> None:
    captured: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured.update(cast(dict[str, object], json.loads(request.content)))
        return httpx.Response(200, text="ok")

    slack = SlackClient(httpx.Client(transport=httpx.MockTransport(handler)))
    slack.send_message(
        "https://hooks.slack.com/services/T123/B123/secret", "<@U123> & <https://evil.test>"
    )

    assert captured["text"] == "&lt;@U123&gt; &amp; &lt;https://evil.test&gt;"


class FakeSlackOAuth:
    is_configured = True

    def authorize_redirect(self, redirect_uri: str) -> Response:
        assert redirect_uri == ("http://localhost:8080/dashboard/destinations/slack/callback")
        return Response(status=302, headers={"Location": "https://slack.example/authorize"})

    def fetch_token(self) -> dict[str, Any]:
        return cast(dict[str, Any], _grant())


class FakeAuthlibClient:
    def authorize_access_token(self) -> dict[str, object]:
        return _grant()


def test_slack_oauth_token_exchange_reuses_state_redirect_uri(
    app: Flask, monkeypatch: MonkeyPatch
) -> None:
    gateway = AuthlibSlackOAuthGateway(app)
    monkeypatch.setattr(gateway, "_client", FakeAuthlibClient())

    assert gateway.fetch_token() == _grant()


def test_slack_oauth_routes_connect_tenant_destination(
    app: Flask, client: FlaskClient, signup: Signup
) -> None:
    with app.app_context():
        _verified_workspace(signup)
    set_slack_oauth(app, FakeSlackOAuth())

    start = client.post("/dashboard/destinations/slack/connect")
    assert start.status_code == 302
    assert start.headers["Location"] == "https://slack.example/authorize"
    callback = client.get("/dashboard/destinations/slack/callback")
    assert callback.status_code == 302

    page = client.get("/dashboard/destinations")
    assert page.status_code == 200
    assert "Mobile Team · #reviews" in page.text
    assert 'src="/static/images/destinations/slack.svg" alt="Slack"' in page.text
    with app.app_context():
        destination = db.session.scalar(db.select(Destination))
        assert destination is not None
        assert destination.workspace_id == db.session.scalar(db.select(Workspace.id))
