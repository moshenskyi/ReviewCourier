from collections.abc import Callable

import pytest
from flask import Flask
from flask.testing import FlaskClient
from werkzeug.test import TestResponse

from app import create_app
from app.extensions import db


@pytest.fixture
def app() -> Flask:
    application = create_app(
        "test",
        {
            "WTF_CSRF_ENABLED": False,
            "RATELIMIT_ENABLED": False,
        },
    )
    with application.app_context():
        db.create_all()
    return application


@pytest.fixture
def client(app: Flask) -> FlaskClient:
    return app.test_client()


@pytest.fixture
def signup(client: FlaskClient) -> Callable[..., TestResponse]:
    def create_account(
        email: str = "owner@example.com",
        password: str = "correct horse battery staple",
        workspace_name: str = "Example Apps",
    ) -> TestResponse:
        return client.post(
            "/auth/signup",
            data={
                "email": email,
                "password": password,
                "password_confirmation": password,
                "workspace_name": workspace_name,
            },
            follow_redirects=False,
        )

    return create_account
