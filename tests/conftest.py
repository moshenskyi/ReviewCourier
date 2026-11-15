import struct
import zlib
from collections.abc import Callable

import pytest
from flask import Flask
from flask.testing import FlaskClient
from werkzeug.test import TestResponse

from app import create_app
from app.extensions import db


@pytest.fixture
def card_png() -> bytes:
    def chunk(kind: bytes, data: bytes) -> bytes:
        return (
            struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
        )

    header = struct.pack(">IIBBBBB", 1200, 630, 8, 2, 0, 0, 0)
    pixels = (b"\x00" + b"\x80" * (1200 * 3)) * 630
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", header)
        + chunk(b"IDAT", zlib.compress(pixels))
        + chunk(b"IEND", b"")
    )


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
