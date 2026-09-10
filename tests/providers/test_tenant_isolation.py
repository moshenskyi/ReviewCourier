from collections.abc import Callable

from flask import Flask
from werkzeug.test import TestResponse

from app.auth.service import RegistrationData, register_account
from app.extensions import db, get_db_session
from app.providers.repository import ProviderConnectionRepository
from app.providers.service import connect_google_play, credential_cipher_from_config
from app.workspaces.models import Workspace

Signup = Callable[..., TestResponse]


def _token(account: str, email: str) -> dict[str, object]:
    return {
        "access_token": f"access-{account}",
        "refresh_token": f"refresh-{account}",
        "expires_at": 4_000_000_000,
        "scope": "openid email https://www.googleapis.com/auth/androidpublisher",
        "userinfo": {"sub": account, "email": email, "email_verified": True},
    }


def test_provider_connections_are_always_loaded_by_workspace(app: Flask, signup: Signup) -> None:
    signup()
    with app.app_context():
        first_workspace = db.session.scalar(
            db.select(Workspace).where(Workspace.name == "Example Apps")
        )
        assert first_workspace is not None
        second_user = register_account(
            get_db_session(),
            RegistrationData(
                email="second@example.com",
                password="another correct horse battery staple",
                workspace_name="Second Apps",
            ),
        )
        second_workspace = db.session.scalar(
            db.select(Workspace).where(Workspace.owner_user_id == second_user.id)
        )
        assert second_workspace is not None
        cipher = credential_cipher_from_config(app.config)
        first = connect_google_play(
            get_db_session(), first_workspace.id, _token("first", "first@example.com"), cipher
        )
        second = connect_google_play(
            get_db_session(), second_workspace.id, _token("second", "second@example.com"), cipher
        )

        repository = ProviderConnectionRepository(get_db_session())
        assert repository.get_google_play_for_workspace(first_workspace.id) == first
        assert repository.get_google_play_for_workspace(second_workspace.id) == second
        assert first.id != second.id
