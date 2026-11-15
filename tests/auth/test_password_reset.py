import hashlib
import re
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from pathlib import Path
from threading import Barrier
from typing import Any, cast
from uuid import UUID, uuid4

import httpx
import pytest
from flask import Flask
from flask.testing import FlaskClient
from kombu.exceptions import OperationalError
from pytest import MonkeyPatch
from sqlalchemy.orm import Session
from werkzeug.test import TestResponse

from app import create_app
from app.auth.models import PasswordResetChallenge, User
from app.auth.service import (
    InvalidPasswordResetError,
    InvalidRegistrationError,
    RegistrationData,
    password_reset_token,
    passwords,
    register_account,
    request_password_reset,
    reset_password,
)
from app.clock import utc_now
from app.destinations.email import EmailClient, set_email_client
from app.extensions import db, get_db_session
from app.tasks.celery_app import create_celery_app
from app.tasks.email import send_password_reset_email

Signup = Callable[..., TestResponse]

NEW_PASSWORD = "a different secure password"


@pytest.fixture
def queued(monkeypatch: MonkeyPatch) -> list[str]:
    messages: list[str] = []
    monkeypatch.setattr(send_password_reset_email, "delay", messages.append)
    return messages


def _token(app: Flask, challenge_id: str) -> str:
    return password_reset_token(cast(str, app.config["SECRET_KEY"]), UUID(challenge_id))


def _submit(client: FlaskClient, token: str, password: str = NEW_PASSWORD) -> TestResponse:
    return client.post(
        "/auth/reset-password",
        data={"token": token, "password": password, "password_confirmation": password},
    )


def test_request_confirmation_is_generic_and_only_identifiers_are_queued(
    app: Flask, client: FlaskClient, signup: Signup, queued: list[str]
) -> None:
    signup()
    known = client.post("/auth/forgot-password", data={"email": "OWNER@example.com"})
    unknown = client.post("/auth/forgot-password", data={"email": "missing@example.com"})
    assert known.status_code == unknown.status_code == 302
    assert known.headers["Location"] == unknown.headers["Location"]
    assert "If an account exists" in client.get(known.headers["Location"]).text
    assert len(queued) == 2
    assert all(str(UUID(identifier)) == identifier for identifier in queued)
    with app.app_context():
        challenges = db.session.scalars(db.select(PasswordResetChallenge)).all()
        assert len(challenges) == 1
        token = _token(app, queued[0])
        assert challenges[0].token_hash == hashlib.sha256(token.encode()).hexdigest()
        assert token not in repr(challenges[0].__dict__)
        assert challenges[0].expires_at.replace(tzinfo=utc_now().tzinfo) > utc_now()
    assert token not in known.text
    with client.session_transaction() as session:
        assert token not in repr(dict(session))


@pytest.mark.parametrize("verified", [False, True])
def test_reset_login_and_revoke_sessions(
    app: Flask, client: FlaskClient, signup: Signup, queued: list[str], verified: bool
) -> None:
    signup()
    with app.app_context():
        user = db.session.scalar(db.select(User))
        assert user is not None
        user_id = user.id
        user.email_verified_at = utc_now() if verified else None
        db.session.commit()
    other = app.test_client()
    other.post(
        "/auth/login",
        data={"email": "owner@example.com", "password": "correct horse battery staple"},
    )
    legacy = app.test_client()
    with legacy.session_transaction() as session:
        session["_user_id"] = str(user_id)
        session["_fresh"] = True
    assert legacy.get("/auth/login").status_code == 302
    client.post("/auth/forgot-password", data={"email": "owner@example.com"})
    resetter = app.test_client()
    response = _submit(resetter, _token(app, queued[0]))
    assert response.status_code == 302
    assert response.headers["Location"].endswith("/auth/login")
    for old_client in (client, other, legacy):
        assert old_client.get("/dashboard").headers["Location"].endswith("/auth/login")
    assert resetter.get("/dashboard").headers["Location"].endswith("/auth/login")
    old = resetter.post(
        "/auth/login",
        data={"email": "owner@example.com", "password": "correct horse battery staple"},
    )
    assert "Invalid email or password" in old.text
    new = resetter.post(
        "/auth/login", data={"email": "owner@example.com", "password": NEW_PASSWORD}
    )
    assert new.status_code == 302
    assert new.headers["Location"].endswith("/dashboard" if verified else "/auth/verify-email")
    with app.app_context():
        user = db.session.get(User, user_id)
        assert user is not None and user.session_version == 1
        assert user.is_verified == verified
        assert user.password_hash is not None and user.password_hash.startswith("$argon2id$")
        assert db.session.scalar(db.select(PasswordResetChallenge)) is None
    assert "invalid or expired" in _submit(resetter, _token(app, queued[0])).text


def test_expired_invalid_and_superseded_links_do_not_change_password(
    app: Flask, client: FlaskClient, signup: Signup, queued: list[str]
) -> None:
    signup()
    client.post("/auth/forgot-password", data={"email": "owner@example.com"})
    first_token = _token(app, queued[-1])
    client.post("/auth/forgot-password", data={"email": "owner@example.com"})
    token = _token(app, queued[-1])
    assert "invalid or expired" in _submit(client, first_token).text
    assert "invalid or expired" in _submit(client, "f" * 64).text
    with app.app_context():
        challenge = db.session.scalar(db.select(PasswordResetChallenge))
        assert challenge is not None
        challenge.expires_at = utc_now() - timedelta(seconds=1)
        db.session.commit()
    assert "invalid or expired" in _submit(client, token).text
    with app.app_context():
        user = db.session.scalar(db.select(User))
        assert user is not None and user.session_version == 0
        assert passwords.verify(user.password_hash, "correct horse battery staple")


@pytest.mark.parametrize("password", ["short", "x" * 129])
def test_password_policy_preserves_challenge(
    app: Flask, client: FlaskClient, signup: Signup, queued: list[str], password: str
) -> None:
    signup()
    client.post("/auth/forgot-password", data={"email": "owner@example.com"})
    token = _token(app, queued[-1])
    assert _submit(client, token, password).status_code == 200
    with app.app_context(), pytest.raises(InvalidRegistrationError):
        reset_password(get_db_session(), token, password)
    mismatch = client.post(
        "/auth/reset-password",
        data={"token": token, "password": NEW_PASSWORD, "password_confirmation": "different"},
    )
    assert "Field must be equal to password" in mismatch.text
    assert _submit(client, token).status_code == 302


def test_missing_and_malformed_tokens_show_actionable_errors(client: FlaskClient) -> None:
    for token in ("", "short", "Z" * 64):
        response = _submit(client, token)
        assert response.status_code == 200
        assert "request a new link" in response.text.lower()
        assert response.headers["Cache-Control"] == "no-store"
        assert response.headers["Referrer-Policy"] == "no-referrer"
    assert "Forgot password?" in client.get("/auth/login").text


def test_queue_failure_is_visible_for_known_and_unknown_accounts(
    app: Flask, client: FlaskClient, signup: Signup, monkeypatch: MonkeyPatch
) -> None:
    signup()

    def unavailable(_identifier: str) -> None:
        raise OperationalError("Unavailable")

    monkeypatch.setattr(send_password_reset_email, "delay", unavailable)
    for email in ("owner@example.com", "missing@example.com"):
        response = client.post("/auth/forgot-password", data={"email": email})
        assert response.status_code == 503
        assert "temporarily unavailable" in response.text


def test_email_retries_reuse_link_and_idempotency_key(app: Flask, signup: Signup) -> None:
    signup()
    messages: list[httpx.Request] = []

    def respond(request: httpx.Request) -> httpx.Response:
        messages.append(request)
        if len(messages) == 1:
            return httpx.Response(503, json={"message": "unavailable"})
        return httpx.Response(200, json={"id": "sent-email"})

    app.config["PUBLIC_BASE_URL"] = "https://reviews.example.com"
    with app.app_context(), httpx.Client(transport=httpx.MockTransport(respond)) as http:
        set_email_client(app, EmailClient("test-key", "sender@example.com", http=http))
        challenge_id = request_password_reset(
            get_db_session(), "owner@example.com", cast(str, app.config["SECRET_KEY"])
        )
        celery = cast(Any, create_celery_app(app))
        celery.conf.task_eager_propagates = False
        task = celery.tasks["app.tasks.email.send_password_reset_email"]
        result = task.apply(args=(str(challenge_id),), throw=False)
        assert result.get() == "sent"
        assert len(messages) == 2
        assert messages[0].content == messages[1].content
        assert messages[0].headers["Idempotency-Key"] == f"password-reset-{challenge_id}"
        token = _token(app, str(challenge_id))
        assert (
            f"https://reviews.example.com/auth/reset-password#token={token}"
            in messages[0].content.decode()
        )
        assert cast(Any, send_password_reset_email).run(str(challenge_id)) == "stale"
        assert len(messages) == 2
        challenge = db.session.get(PasswordResetChallenge, challenge_id)
        assert challenge is not None and challenge.sent_at is not None
        assert challenge.attempt_count == 2


@pytest.mark.parametrize("status", [400, 503])
def test_email_failures_are_bounded(app: Flask, signup: Signup, status: int) -> None:
    signup()
    calls: list[httpx.Request] = []

    def respond(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return httpx.Response(status, json={"message": "rejected"})

    with app.app_context(), httpx.Client(transport=httpx.MockTransport(respond)) as http:
        set_email_client(app, EmailClient("test-key", "sender@example.com", http=http))
        identifier = request_password_reset(
            get_db_session(), "owner@example.com", cast(str, app.config["SECRET_KEY"])
        )
        celery = cast(Any, create_celery_app(app))
        celery.conf.task_eager_propagates = False
        task = celery.tasks["app.tasks.email.send_password_reset_email"]
        result = task.apply(args=(str(identifier),), throw=False)
        if status == 400:
            assert result.get() == "failed"
        else:
            assert result.failed()
        assert len(calls) == (1 if status == 400 else 4)
        assert cast(Any, send_password_reset_email).run(str(identifier)) == "stale"


def test_email_skips_unknown_expired_superseded_and_consumed_challenges(
    app: Flask, signup: Signup
) -> None:
    signup()
    with app.app_context():
        secret = cast(str, app.config["SECRET_KEY"])
        first = request_password_reset(get_db_session(), "owner@example.com", secret)
        second = request_password_reset(get_db_session(), "owner@example.com", secret)
        assert cast(Any, send_password_reset_email).run(str(first)) == "stale"
        assert cast(Any, send_password_reset_email).run(str(uuid4())) == "stale"
        challenge = db.session.get(PasswordResetChallenge, second)
        assert challenge is not None
        challenge.expires_at = utc_now() - timedelta(seconds=1)
        db.session.commit()
        assert cast(Any, send_password_reset_email).run(str(second)) == "stale"
        third = request_password_reset(get_db_session(), "owner@example.com", secret)
        reset_password(get_db_session(), password_reset_token(secret, third), NEW_PASSWORD)
        assert cast(Any, send_password_reset_email).run(str(third)) == "stale"


@pytest.mark.parametrize("endpoint", ["forgot-password", "reset-password"])
def test_reset_forms_require_csrf(endpoint: str) -> None:
    app = create_app("test", {"WTF_CSRF_ENABLED": True, "RATELIMIT_ENABLED": False})
    with app.app_context():
        db.create_all()
    client = app.test_client()
    assert client.post(f"/auth/{endpoint}").status_code == 400
    page = client.get(f"/auth/{endpoint}")
    csrf = re.search(r'name="csrf_token"[^>]*value="([^"]+)"', page.text)
    assert csrf is not None
    response = client.post(f"/auth/{endpoint}", data={"csrf_token": csrf.group(1)})
    assert response.status_code == 200


@pytest.mark.parametrize("known", [False, True])
def test_reset_account_limit_is_shared_across_ips(queued: list[str], known: bool) -> None:
    app = create_app(
        "test",
        {
            "WTF_CSRF_ENABLED": False,
            "RATELIMIT_ENABLED": True,
            "RATELIMIT_STORAGE_URI": "memory://",
        },
    )
    with app.app_context():
        db.create_all()
        if known:
            register_account(
                get_db_session(), RegistrationData("owner@example.com", NEW_PASSWORD, "Example")
            )
    client = app.test_client()
    responses = [
        client.post(
            "/auth/forgot-password",
            data={"email": "OWNER@example.com" if index % 2 else "owner@example.com"},
            environ_overrides={"REMOTE_ADDR": f"192.0.2.{index + 1}"},
        )
        for index in range(4)
    ]
    assert responses[-1].status_code == 429
    assert len(queued) == 3


def test_reset_ip_limits(queued: list[str]) -> None:
    app = create_app(
        "test",
        {
            "WTF_CSRF_ENABLED": False,
            "RATELIMIT_ENABLED": True,
            "RATELIMIT_STORAGE_URI": "memory://",
        },
    )
    with app.app_context():
        db.create_all()
    client = app.test_client()
    responses = [
        client.post("/auth/forgot-password", data={"email": f"missing{index}@example.com"})
        for index in range(6)
    ]
    assert responses[-1].status_code == 429
    resets = [_submit(client, "f" * 64) for _ in range(11)]
    assert resets[-1].status_code == 429


def test_concurrent_reset_consumes_challenge_once(tmp_path: Path, monkeypatch: MonkeyPatch) -> None:
    app = create_app("test", {"SQLALCHEMY_DATABASE_URI": f"sqlite:///{tmp_path / 'reset.sqlite'}"})
    with app.app_context():
        db.create_all()
        user = register_account(
            get_db_session(), RegistrationData("owner@example.com", NEW_PASSWORD, "Example")
        )
        user_id = user.id
        secret = cast(str, app.config["SECRET_KEY"])
        identifier = request_password_reset(get_db_session(), user.email, secret)
        token = password_reset_token(secret, identifier)
        engine = db.engine

    barrier = Barrier(2)
    original_hash = passwords.hash

    def hash_after_both_read(password: str) -> str:
        barrier.wait(timeout=10)
        return original_hash(password)

    monkeypatch.setattr(passwords, "hash", hash_after_both_read)

    def submit(password: str) -> str:
        with Session(engine) as session:
            try:
                reset_password(session, token, password)
            except InvalidPasswordResetError:
                return "rejected"
            return password

    with ThreadPoolExecutor(max_workers=2) as executor:
        first = executor.submit(submit, "first concurrent password")
        second = executor.submit(submit, "second concurrent password")
        results = [first.result(timeout=15), second.result(timeout=15)]
    assert results.count("rejected") == 1
    winner = next(value for value in results if value != "rejected")
    with Session(engine) as session:
        user = session.get(User, user_id)
        assert user is not None and user.session_version == 1
        assert passwords.verify(user.password_hash, winner)
        assert session.scalar(db.select(PasswordResetChallenge)) is None
