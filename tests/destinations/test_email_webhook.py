import json
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any, cast
from uuid import UUID, uuid4

import httpx
import pytest
from flask import Flask
from flask.testing import FlaskClient
from pytest import MonkeyPatch
from werkzeug.test import TestResponse

from app.auth.models import User
from app.auth.service import RegistrationData, register_account
from app.destinations.domain import DestinationType, EmailMessage
from app.destinations.email import EmailClient, set_email_client
from app.destinations.errors import (
    DestinationError,
    PermanentDestinationError,
    TransientDestinationError,
)
from app.destinations.models import Delivery, DestinationEmailChallenge
from app.destinations.repository import DeliveryRepository, DestinationRepository
from app.destinations.service import (
    connect_email,
    connect_webhook,
    disconnect_destination,
    prepare_claimed_external_delivery,
    queue_test_delivery,
    record_delivery_success,
    verify_destination_email,
)
from app.extensions import db, get_db_session
from app.providers.service import credential_cipher_from_config
from app.tasks.delivery import deliver_external, schedule_due_deliveries
from app.workspaces.models import Workspace

Signup = Callable[..., TestResponse]


def _workspace(signup: Signup) -> Workspace:
    signup()
    user = db.session.scalar(db.select(User))
    workspace = db.session.scalar(db.select(Workspace))
    assert user is not None and workspace is not None
    user.email_verified_at = datetime.now(UTC)
    db.session.commit()
    return workspace


def _email(app: Flask, workspace: Workspace, *, now: datetime | None = None) -> str:
    return connect_email(
        get_db_session(),
        workspace.id,
        "Reviews@Example.com",
        credential_cipher_from_config(app.config),
        cast(str, app.config["SECRET_KEY"]),
        now=now,
    ).code


def _claim() -> tuple[UUID, UUID]:
    claim = DeliveryRepository(get_db_session()).claim_due(
        datetime.now(UTC), limit=1, lease_duration=timedelta(minutes=5)
    )[0]
    return claim.delivery_id, claim.lease_token


def test_email_stays_pending_after_verification_delivery(app: Flask, signup: Signup) -> None:
    with app.app_context():
        workspace = _workspace(signup)
        code = _email(app, workspace)
        destination = DestinationRepository(get_db_session()).get_for_workspace(
            workspace.id, "email"
        )
        assert destination is not None and destination.encrypted_config is not None
        assert b"example.com" not in destination.encrypted_config
        assert destination.status == "pending_verification"
        challenge = db.session.scalar(db.select(DestinationEmailChallenge))
        assert challenge is not None and code not in challenge.code_hash
        with pytest.raises(DestinationError):
            queue_test_delivery(get_db_session(), workspace.id, DestinationType.EMAIL)
        delivery_id, token = _claim()
        message = prepare_claimed_external_delivery(
            get_db_session(),
            delivery_id,
            token,
            credential_cipher_from_config(app.config),
            cast(str, app.config["SECRET_KEY"]),
            now=datetime.now(UTC),
        )
        assert isinstance(message, EmailMessage)
        assert message.email == "reviews@example.com" and code in message.text
        assert message.idempotency_key == f"delivery-{delivery_id}"
        assert message.html is None
        assert record_delivery_success(
            get_db_session(), delivery_id, token, "email-123", now=datetime.now(UTC)
        )
        assert destination.status == "pending_verification"
        verify_destination_email(
            get_db_session(), workspace.id, code, cast(str, app.config["SECRET_KEY"])
        )
        assert destination.status == "connected"
        assert db.session.scalar(db.select(DestinationEmailChallenge)) is None
        with pytest.raises(DestinationError):
            verify_destination_email(
                get_db_session(), workspace.id, code, cast(str, app.config["SECRET_KEY"])
            )


@pytest.mark.parametrize("email_verification", [True, False])
def test_history_explains_filtered_messages_without_waiting(
    app: Flask, client: FlaskClient, signup: Signup, email_verification: bool
) -> None:
    with app.app_context():
        workspace = _workspace(signup)
        code = _email(app, workspace)
        workspace_id = workspace.id

    assert "Waiting" in client.get("/dashboard/deliveries").text

    with app.app_context():
        verify_destination_email(
            get_db_session(), workspace_id, code, cast(str, app.config["SECRET_KEY"])
        )
        delivery = db.session.scalar(db.select(Delivery))
        assert delivery is not None
        assert delivery.status == "filtered"
        assert delivery.attempt_count == 0
        if not email_verification:
            delivery.email_verification_id = None
            db.session.commit()

    history = client.get("/dashboard/deliveries")
    assert history.status_code == 200
    assert "Filtered" in history.text
    expected = (
        "Verification message skipped after email confirmation."
        if email_verification
        else "Skipped by delivery rules."
    )
    assert expected in history.text
    assert "Waiting" not in history.text


@pytest.mark.parametrize("expired", [False, True])
def test_email_verification_expiry_and_attempt_limit(
    app: Flask, signup: Signup, expired: bool
) -> None:
    with app.app_context():
        workspace = _workspace(signup)
        issued_at = datetime.now(UTC) - timedelta(hours=1) if expired else datetime.now(UTC)
        code = _email(app, workspace, now=issued_at)
        if not expired:
            wrong_code = "00000000" if code != "00000000" else "11111111"
            for _ in range(10):
                with pytest.raises(DestinationError):
                    verify_destination_email(
                        get_db_session(),
                        workspace.id,
                        wrong_code,
                        cast(str, app.config["SECRET_KEY"]),
                    )
        with pytest.raises(DestinationError):
            verify_destination_email(
                get_db_session(), workspace.id, code, cast(str, app.config["SECRET_KEY"])
            )
        destination = DestinationRepository(get_db_session()).get_for_workspace(
            workspace.id, "email"
        )
        assert destination is not None and destination.status == "pending_verification"


def test_email_replacement_invalidates_old_code_claim_and_disconnect_wipes_config(
    app: Flask, signup: Signup
) -> None:
    with app.app_context():
        workspace = _workspace(signup)
        old_code = _email(app, workspace)
        old_id, old_token = _claim()
        new_code = _email(app, workspace)
        assert (
            prepare_claimed_external_delivery(
                get_db_session(),
                old_id,
                old_token,
                credential_cipher_from_config(app.config),
                cast(str, app.config["SECRET_KEY"]),
                now=datetime.now(UTC),
            )
            is None
        )
        with pytest.raises(DestinationError):
            verify_destination_email(
                get_db_session(), workspace.id, old_code, cast(str, app.config["SECRET_KEY"])
            )
        verify_destination_email(
            get_db_session(), workspace.id, new_code, cast(str, app.config["SECRET_KEY"])
        )
        queue_test_delivery(get_db_session(), workspace.id, DestinationType.EMAIL)
        assert disconnect_destination(get_db_session(), workspace.id, DestinationType.EMAIL)
        destination = DestinationRepository(get_db_session()).get_for_workspace(
            workspace.id, "email"
        )
        assert destination is not None and destination.encrypted_config is None
        assert destination.config_nonce is None and destination.encryption_key_version is None
        assert not DeliveryRepository(get_db_session()).claim_due(
            datetime.now(UTC), limit=10, lease_duration=timedelta(minutes=5)
        )


def test_email_task_uses_provider_idempotency_and_ignores_stale_claim(
    app: Flask, signup: Signup
) -> None:
    sent: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        sent.append(request)
        return httpx.Response(200, json={"id": "mail-123"})

    with app.app_context():
        workspace = _workspace(signup)
        code = _email(app, workspace)
        verify_destination_email(
            get_db_session(), workspace.id, code, cast(str, app.config["SECRET_KEY"])
        )
        queue_test_delivery(get_db_session(), workspace.id, DestinationType.EMAIL)
        delivery_id, token = _claim()
        set_email_client(
            app,
            EmailClient(
                "provider-key",
                "sender@example.com",
                httpx.Client(transport=httpx.MockTransport(handler)),
            ),
        )
        assert cast(Any, deliver_external).run(str(delivery_id), str(token)) == {
            "status": "delivered"
        }
        assert cast(Any, deliver_external).run(str(delivery_id), str(token)) == {"status": "stale"}
        assert len(sent) == 1
        assert sent[0].headers["Idempotency-Key"] == f"delivery-{delivery_id}"
        payload = cast(dict[str, object], json.loads(sent[0].content))
        assert payload["to"] == ["reviews@example.com"]
        assert "Test notification" in cast(str, payload["text"])
        assert "Test notification" in cast(str, payload["html"])
        assert payload["subject"] == "ReviewCourier · Example App · Test notification"
        delivery = db.session.get(Delivery, delivery_id)
        assert delivery is not None and delivery.provider_message_id == "mail-123"


@pytest.mark.parametrize(
    "status,name,retry",
    [
        (429, "rate_limit_exceeded", True),
        (503, "internal_server_error", True),
        (409, "concurrent_idempotent_requests", True),
        (409, "invalid_idempotent_request", False),
        (401, "validation_error", False),
    ],
)
def test_email_provider_error_mapping(status: int, name: str, retry: bool) -> None:
    client = EmailClient(
        "key",
        "sender@example.com",
        httpx.Client(
            transport=httpx.MockTransport(
                lambda _request: httpx.Response(
                    status, json={"name": name, "message": "secret-provider-message"}
                )
            )
        ),
    )
    error_type = TransientDestinationError if retry else PermanentDestinationError
    with pytest.raises(error_type) as caught:
        client.send(
            EmailMessage("reviews@example.com", "Review", "<script>untrusted</script>", "key-1")
        )
    assert "secret-provider-message" not in str(caught.value)


def test_scheduler_dispatches_pending_email_and_webhook_to_external_task(
    app: Flask, signup: Signup, monkeypatch: MonkeyPatch
) -> None:
    dispatched: list[tuple[str, str]] = []

    def capture(*, args: tuple[str, str]) -> None:
        dispatched.append(args)

    with app.app_context():
        workspace = _workspace(signup)
        _email(app, workspace)
        connect_webhook(
            get_db_session(),
            workspace.id,
            "https://example.com/hook",
            credential_cipher_from_config(app.config),
        )
        queue_test_delivery(get_db_session(), workspace.id, DestinationType.WEBHOOK)
        monkeypatch.setattr(deliver_external, "apply_async", capture)
        assert cast(Any, schedule_due_deliveries).run() == 2
        assert len(dispatched) == 2


def test_destination_routes_protect_verification_and_one_time_secret(
    app: Flask, client: FlaskClient, signup: Signup
) -> None:
    with app.app_context():
        _workspace(signup)
    response = client.post(
        "/dashboard/destinations/email/connect", data={"email": "reviews@example.com"}
    )
    assert response.status_code == 200 and response.headers["Cache-Control"] == "no-store"
    with app.app_context():
        challenge = db.session.scalar(db.select(DestinationEmailChallenge))
        assert challenge is not None
        from app.destinations.service import destination_email_code

        code = destination_email_code(cast(str, app.config["SECRET_KEY"]), challenge.id)
    assert code in response.text
    assert code not in client.get("/dashboard/destinations").text
    assert "Email verification" in client.get("/dashboard/deliveries").text
    verified = client.post(
        "/dashboard/destinations/email/verify", data={"code": code}, follow_redirects=True
    )
    assert "Email destination verified" in verified.text
    created = client.post(
        "/dashboard/destinations/webhook/connect",
        data={"url": "https://example.com/secret-path?key=secret-value"},
    )
    assert created.status_code == 200 and created.headers["Cache-Control"] == "no-store"
    assert 'id="webhook-signing-secret"' in created.text
    assert "secret-path" not in created.text and "secret-value" not in created.text
    assert 'id="webhook-signing-secret"' not in client.get("/dashboard/destinations").text
    assert client.post("/dashboard/destinations/bogus/test").status_code == 404


def test_another_tenant_cannot_verify_test_or_disconnect_destination(
    app: Flask, client: FlaskClient, signup: Signup
) -> None:
    with app.app_context():
        workspace = _workspace(signup)
        workspace_id = workspace.id
        code = _email(app, workspace)
        register_account(
            get_db_session(),
            RegistrationData("second@example.com", "correct horse battery staple", "Other Team"),
        )
        second = db.session.scalar(db.select(User).where(User.email == "second@example.com"))
        assert second is not None
        second.email_verified_at = datetime.now(UTC)
        db.session.commit()
    client.post("/auth/logout")
    client.post(
        "/auth/login",
        data={"email": "second@example.com", "password": "correct horse battery staple"},
    )
    assert "reviews@example.com" not in client.get("/dashboard/destinations").text
    invalid = client.post(
        "/dashboard/destinations/email/verify", data={"code": code}, follow_redirects=True
    )
    assert "invalid or expired" in invalid.text
    client.post(
        "/dashboard/destinations/email/disconnect", data={"workspace_id": str(workspace_id)}
    )
    with app.app_context():
        destination = DestinationRepository(get_db_session()).get_for_workspace(
            workspace_id, "email"
        )
        assert destination is not None and destination.status == "pending_verification"
        assert destination.encrypted_config is not None


def test_new_destination_routes_require_verified_account_and_csrf(
    app: Flask, client: FlaskClient, signup: Signup
) -> None:
    signup()
    for path in (
        "email/connect",
        "email/verify",
        "webhook/connect",
        "email/test",
        "webhook/disconnect",
    ):
        response = client.post("/dashboard/destinations/" + path)
        assert response.status_code == 302 and response.headers["Location"].endswith(
            "/auth/verify-email"
        )
    app.config["WTF_CSRF_ENABLED"] = True
    assert (
        client.post(
            "/dashboard/destinations/webhook/connect", data={"url": "https://example.com"}
        ).status_code
        == 400
    )


def test_task_retries_then_stops_with_sanitized_error(
    app: Flask, signup: Signup, monkeypatch: MonkeyPatch
) -> None:
    retries: list[float] = []

    class RetriedError(Exception):
        pass

    def retry(*, exc: Exception, countdown: float) -> None:
        assert "secret-provider-message" not in str(exc)
        retries.append(countdown)
        raise RetriedError

    with app.app_context():
        workspace = _workspace(signup)
        code = _email(app, workspace)
        verify_destination_email(
            get_db_session(), workspace.id, code, cast(str, app.config["SECRET_KEY"])
        )
        queue_test_delivery(get_db_session(), workspace.id, DestinationType.EMAIL)
        delivery_id, token = _claim()
        set_email_client(
            app,
            EmailClient(
                "key",
                "sender@example.com",
                httpx.Client(
                    transport=httpx.MockTransport(
                        lambda _request: httpx.Response(503, text="secret-provider-message")
                    )
                ),
            ),
        )
        monkeypatch.setattr(deliver_external, "retry", retry)
        with pytest.raises(RetriedError):
            cast(Any, deliver_external).run(str(delivery_id), str(token))
        delivery = db.session.get(Delivery, delivery_id)
        assert delivery is not None and delivery.status == "retrying" and retries
        delivery.attempt_count = 3
        delivery.available_at = datetime.now(UTC)
        db.session.commit()
        assert cast(Any, deliver_external).run(str(delivery_id), str(token)) == {"status": "failed"}
        assert delivery.status == "failed" and delivery.destination.status == "needs_attention"
        assert (
            delivery.error_message is not None
            and "secret-provider-message" not in delivery.error_message
        )


def test_foreign_verification_id_cannot_be_used(app: Flask, signup: Signup) -> None:
    with app.app_context():
        workspace = _workspace(signup)
        _email(app, workspace)
        delivery_id, token = _claim()
        delivery = db.session.get(Delivery, delivery_id)
        assert delivery is not None
        delivery.email_verification_id = uuid4()
        db.session.commit()
        with pytest.raises(PermanentDestinationError):
            prepare_claimed_external_delivery(
                get_db_session(),
                delivery_id,
                token,
                credential_cipher_from_config(app.config),
                cast(str, app.config["SECRET_KEY"]),
                now=datetime.now(UTC),
            )


def test_in_flight_duplicate_is_ignored_and_expired_lease_is_recovered(
    app: Flask, signup: Signup
) -> None:
    with app.app_context():
        workspace = _workspace(signup)
        _email(app, workspace)
        delivery_id, token = _claim()
        session = get_db_session()
        cipher = credential_cipher_from_config(app.config)
        secret = cast(str, app.config["SECRET_KEY"])
        now = datetime.now(UTC)
        first = prepare_claimed_external_delivery(
            session, delivery_id, token, cipher, secret, now=now
        )
        assert isinstance(first, EmailMessage)
        assert (
            prepare_claimed_external_delivery(session, delivery_id, token, cipher, secret, now=now)
            is None
        )
        later = now + timedelta(minutes=6)
        claim = DeliveryRepository(session).claim_due(
            later, limit=1, lease_duration=timedelta(minutes=5)
        )[0]
        assert claim.lease_token != token
        second = prepare_claimed_external_delivery(
            session, delivery_id, claim.lease_token, cipher, secret, now=later
        )
        assert second == first


@pytest.mark.parametrize("email", ["", "invalid", "a@example.com\r\nBcc:evil@example.com"])
def test_email_address_validation(app: Flask, signup: Signup, email: str) -> None:
    with app.app_context():
        workspace = _workspace(signup)
        with pytest.raises(DestinationError):
            connect_email(
                get_db_session(),
                workspace.id,
                email,
                credential_cipher_from_config(app.config),
                cast(str, app.config["SECRET_KEY"]),
            )
