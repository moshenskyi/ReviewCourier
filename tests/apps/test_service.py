from collections.abc import Callable
from time import time

from flask import Flask
from werkzeug.test import TestResponse

from app.apps.service import verify_and_add_google_play_app
from app.extensions import db, get_db_session
from app.providers.google_play.schemas import OAuthCredential
from app.providers.repository import ProviderConnectionRepository
from app.providers.service import (
    connect_google_play,
    credential_cipher_from_config,
    decrypt_google_credential,
)
from app.workspaces.models import Workspace

Signup = Callable[..., TestResponse]


class RecordingVerifier:
    def __init__(self) -> None:
        self.access_token: str | None = None

    def verify_package_access(self, access_token: str, package_name: str) -> None:
        self.access_token = access_token
        assert package_name == "com.example.refreshed"


class RotatingTokenRefresher:
    def refresh(self, refresh_token: str) -> OAuthCredential:
        assert refresh_token == "original-refresh"
        return OAuthCredential(
            access_token="rotated-access",
            expires_at=time() + 3600,
            scope="https://www.googleapis.com/auth/androidpublisher",
        )


def test_expired_access_token_is_refreshed_and_reencrypted(app: Flask, signup: Signup) -> None:
    signup()
    with app.app_context():
        workspace = db.session.scalar(db.select(Workspace))
        assert workspace is not None
        cipher = credential_cipher_from_config(app.config)
        connect_google_play(
            get_db_session(),
            workspace.id,
            {
                "access_token": "expired-access",
                "refresh_token": "original-refresh",
                "expires_at": time() - 60,
                "scope": "openid email https://www.googleapis.com/auth/androidpublisher",
                "userinfo": {
                    "sub": "account-123",
                    "email": "owner@example.com",
                    "email_verified": True,
                },
            },
            cipher,
        )
        verifier = RecordingVerifier()

        verify_and_add_google_play_app(
            get_db_session(),
            workspace.id,
            "com.example.refreshed",
            cipher,
            verifier,
            RotatingTokenRefresher(),
        )

        assert verifier.access_token == "rotated-access"
        connection = ProviderConnectionRepository(get_db_session()).get_google_play_for_workspace(
            workspace.id
        )
        assert connection is not None
        stored = decrypt_google_credential(connection, cipher)
        assert stored.access_token == "rotated-access"
        assert stored.refresh_token == "original-refresh"
