import re
from collections.abc import Callable
from datetime import timedelta

from flask import Flask
from flask.testing import FlaskClient
from werkzeug.test import TestResponse

from app.auth.models import EmailVerificationChallenge, User
from app.clock import utc_now
from app.extensions import db
from app.workspaces.models import Workspace, WorkspaceMember

Signup = Callable[..., TestResponse]


def test_signup_creates_account_workspace_and_hashed_challenge(
    app: Flask, client: FlaskClient, signup: Signup
) -> None:
    response = signup()

    assert response.status_code == 302
    assert response.headers["Location"].endswith("/auth/verify-email")
    with app.app_context():
        user = db.session.scalar(db.select(User))
        workspace = db.session.scalar(db.select(Workspace))
        membership = db.session.scalar(db.select(WorkspaceMember))
        challenge = db.session.scalar(db.select(EmailVerificationChallenge))
        assert user is not None
        assert user.email == "owner@example.com"
        assert user.password_hash is not None
        assert user.password_hash.startswith("$argon2id$")
        assert "correct horse" not in user.password_hash
        assert workspace is not None and workspace.owner_user_id == user.id
        assert membership is not None and membership.role == "owner"
        assert challenge is not None
        assert len(challenge.code_hash) == 64


def test_signup_verify_logout_and_login_flow(client: FlaskClient, signup: Signup) -> None:
    signup()
    blocked = client.get("/dashboard")
    assert blocked.status_code == 302
    assert blocked.headers["Location"].endswith("/auth/verify-email")

    verification_page = client.get("/auth/verify-email")
    match = re.search(rb"Local development code:.*?([0-9]{8})", verification_page.data, re.S)
    assert match is not None
    code = match.group(1).decode()

    verified = client.post("/auth/verify-email", data={"code": code})
    assert verified.status_code == 302
    assert verified.headers["Location"].endswith("/dashboard")
    dashboard = client.get("/dashboard")
    assert dashboard.status_code == 200
    assert b"No apps connected yet" in dashboard.data

    logged_out = client.post("/auth/logout")
    assert logged_out.status_code == 302
    assert client.get("/dashboard").headers["Location"].endswith("/auth/login")

    failed = client.post(
        "/auth/login",
        data={"email": "owner@example.com", "password": "wrong password"},
    )
    assert b"Invalid email or password" in failed.data
    signed_in = client.post(
        "/auth/login",
        data={
            "email": "OWNER@example.com",
            "password": "correct horse battery staple",
        },
    )
    assert signed_in.status_code == 302
    assert signed_in.headers["Location"].endswith("/dashboard")


def test_duplicate_signup_does_not_create_partial_workspace(
    app: Flask, client: FlaskClient, signup: Signup
) -> None:
    signup()
    client.post("/auth/logout")
    response = signup(email="OWNER@example.com", workspace_name="Duplicate")

    assert b"already exists" in response.data
    with app.app_context():
        assert db.session.scalar(db.select(db.func.count()).select_from(User)) == 1
        assert db.session.scalar(db.select(db.func.count()).select_from(Workspace)) == 1


def test_expired_verification_code_is_rejected(
    app: Flask, client: FlaskClient, signup: Signup
) -> None:
    signup()
    page = client.get("/auth/verify-email")
    match = re.search(rb"([0-9]{8})", page.data)
    assert match is not None
    with app.app_context():
        challenge = db.session.scalar(db.select(EmailVerificationChallenge))
        assert challenge is not None
        challenge.expires_at = utc_now() - timedelta(minutes=1)
        db.session.commit()

    response = client.post("/auth/verify-email", data={"code": match.group(1).decode()})

    assert response.status_code == 200
    assert b"invalid or expired" in response.data
