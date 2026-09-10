from collections.abc import Callable

import pytest
from flask import Flask
from werkzeug.test import TestResponse

from app.extensions import db, get_db_session
from app.providers.errors import PermanentProviderError
from app.providers.models import ProviderConnection
from app.providers.service import (
    connect_google_play,
    credential_cipher_from_config,
    decrypt_google_credential,
)
from app.workspaces.models import Workspace

Signup = Callable[..., TestResponse]


def _token() -> dict[str, object]:
    return {
        "access_token": "access-secret",
        "refresh_token": "refresh-secret",
        "token_type": "Bearer",
        "expires_at": 4_000_000_000,
        "scope": "openid email https://www.googleapis.com/auth/androidpublisher",
        "userinfo": {
            "sub": "google-account-123",
            "email": "Owner@Example.com",
            "email_verified": True,
        },
    }


def test_connection_credentials_are_encrypted_at_rest(app: Flask, signup: Signup) -> None:
    signup()
    with app.app_context():
        workspace = db.session.scalar(db.select(Workspace))
        assert workspace is not None
        cipher = credential_cipher_from_config(app.config)

        connection = connect_google_play(get_db_session(), workspace.id, _token(), cipher)

        assert b"access-secret" not in connection.encrypted_access_data
        assert b"refresh-secret" not in connection.encrypted_access_data
        assert connection.account_email == "owner@example.com"
        stored = decrypt_google_credential(connection, cipher)
        assert stored.refresh_token == "refresh-secret"
        assert db.session.scalar(db.select(ProviderConnection)) is not None


def test_reconnect_does_not_mix_credentials_between_google_accounts(
    app: Flask, signup: Signup
) -> None:
    signup()
    with app.app_context():
        workspace = db.session.scalar(db.select(Workspace))
        assert workspace is not None
        cipher = credential_cipher_from_config(app.config)
        connect_google_play(get_db_session(), workspace.id, _token(), cipher)
        switched_account = _token()
        switched_account.pop("refresh_token")
        userinfo = switched_account["userinfo"]
        assert isinstance(userinfo, dict)
        userinfo["sub"] = "different-google-account"

        with pytest.raises(PermanentProviderError, match="offline access"):
            connect_google_play(get_db_session(), workspace.id, switched_account, cipher)
