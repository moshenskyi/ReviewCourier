from collections.abc import Callable
from typing import Any

from flask import Flask, Response
from flask.testing import FlaskClient
from werkzeug.test import TestResponse

from app.apps.models import MobileApp
from app.auth.models import User
from app.clock import utc_now
from app.extensions import db
from app.providers.errors import TransientProviderError
from app.providers.google_play.client import (
    GoogleOAuthTokenClient,
    GooglePlayReviewsClient,
    set_reviews_client,
    set_token_client,
)
from app.providers.google_play.oauth import set_google_oauth
from app.providers.google_play.schemas import OAuthCredential
from app.providers.models import ProviderConnection

Signup = Callable[..., TestResponse]


class FakeOAuthGateway:
    is_configured = True

    def authorize_redirect(self, redirect_uri: str) -> Response:
        assert redirect_uri.endswith("/dashboard/google-play/callback")
        return Response(status=302, headers={"Location": "https://accounts.example/authorize"})

    def fetch_token(self) -> dict[str, Any]:
        return {
            "access_token": "access-secret",
            "refresh_token": "refresh-secret",
            "expires_at": 4_000_000_000,
            "scope": "openid email https://www.googleapis.com/auth/androidpublisher",
            "userinfo": {
                "sub": "account-123",
                "email": "owner@example.com",
                "email_verified": True,
            },
        }


class FakeReviewsClient(GooglePlayReviewsClient):
    def verify_package_access(self, access_token: str, package_name: str) -> None:
        assert access_token == "access-secret"
        assert package_name == "com.example.app"


class FakeTokenClient(GoogleOAuthTokenClient):
    def __init__(self) -> None:
        self.revoked: str | None = None

    def refresh(self, refresh_token: str) -> OAuthCredential:
        raise AssertionError("Fresh test credentials must not be refreshed")

    def revoke(self, token: str) -> None:
        self.revoked = token


class UnavailableOAuthGateway(FakeOAuthGateway):
    def authorize_redirect(self, redirect_uri: str) -> Response:
        raise TransientProviderError("provider detail must not escape")


def test_google_oauth_package_verification_and_disconnect_flow(
    app: Flask, client: FlaskClient, signup: Signup
) -> None:
    signup()
    with app.app_context():
        user = db.session.scalar(db.select(User))
        assert user is not None
        user.email_verified_at = utc_now()
        db.session.commit()
    oauth = FakeOAuthGateway()
    reviews = FakeReviewsClient()
    tokens = FakeTokenClient()
    set_google_oauth(app, oauth)
    set_reviews_client(app, reviews)
    set_token_client(app, tokens)

    start = client.post("/dashboard/google-play/connect")
    assert start.status_code == 302
    assert start.headers["Location"] == "https://accounts.example/authorize"

    callback = client.get("/dashboard/google-play/callback")
    assert callback.status_code == 302
    page = client.get("/dashboard/apps")
    assert b"owner@example.com" in page.data

    added = client.post("/dashboard/google-play/apps", data={"package_name": "com.example.app"})
    assert added.status_code == 302
    page = client.get("/dashboard/apps")
    assert b"com.example.app" in page.data
    assert b"Google Play \xc2\xb7 Connected" in page.data
    assert b"Healthy" not in page.data

    dashboard = client.get("/dashboard")
    assert dashboard.status_code == 200
    assert b"Connected apps" in dashboard.data
    assert b"com.example.app" in dashboard.data
    assert b"No apps connected yet" not in dashboard.data
    with app.app_context():
        assert db.session.scalar(db.select(MobileApp)) is not None

    disconnected = client.post("/dashboard/google-play/disconnect")
    assert disconnected.status_code == 302
    assert tokens.revoked == "refresh-secret"
    with app.app_context():
        assert db.session.scalar(db.select(ProviderConnection)) is None
        assert db.session.scalar(db.select(MobileApp)) is None


def test_google_oauth_outage_returns_to_apps_with_sanitized_error(
    app: Flask, client: FlaskClient, signup: Signup
) -> None:
    signup()
    with app.app_context():
        user = db.session.scalar(db.select(User))
        assert user is not None
        user.email_verified_at = utc_now()
        db.session.commit()
    set_google_oauth(app, UnavailableOAuthGateway())

    response = client.post("/dashboard/google-play/connect", follow_redirects=True)

    assert response.status_code == 200
    assert b"Google authorization is temporarily unavailable" in response.data
    assert b"provider detail must not escape" not in response.data
