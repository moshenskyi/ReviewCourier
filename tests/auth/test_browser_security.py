from app import create_app
from app.extensions import db


def test_csrf_rejects_signup_without_token() -> None:
    app = create_app(
        "test",
        {
            "WTF_CSRF_ENABLED": True,
            "RATELIMIT_ENABLED": False,
        },
    )
    with app.app_context():
        db.create_all()

    response = app.test_client().post(
        "/auth/signup",
        data={
            "email": "owner@example.com",
            "password": "correct horse battery staple",
            "password_confirmation": "correct horse battery staple",
            "workspace_name": "Example",
        },
    )

    assert response.status_code == 400
    assert b"form expired or was invalid" in response.data


def test_login_is_rate_limited() -> None:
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
        client.post(
            "/auth/login",
            data={"email": "missing@example.com", "password": "wrong-password"},
        )
        for _ in range(11)
    ]

    assert responses[-1].status_code == 429
    assert b"Too many requests" in responses[-1].data
