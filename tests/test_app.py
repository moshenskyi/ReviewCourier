import pytest

from app import create_app


def test_factory_uses_test_profile() -> None:
    app = create_app("test")

    assert app.config["TESTING"] is True
    assert app.config["ENVIRONMENT"] == "test"
    assert app.config["SESSION_COOKIE_SECURE"] is False


def test_unknown_profile_is_rejected() -> None:
    with pytest.raises(ValueError, match="Unknown configuration profile"):
        create_app("preview")


def test_production_requires_explicit_secrets(monkeypatch: pytest.MonkeyPatch) -> None:
    for variable in ("DATABASE_URL", "REDIS_URL", "SECRET_KEY"):
        monkeypatch.delenv(variable, raising=False)

    with pytest.raises(RuntimeError, match="DATABASE_URL, REDIS_URL, SECRET_KEY"):
        create_app("production")


def test_production_enables_secure_browser_controls(monkeypatch: pytest.MonkeyPatch) -> None:
    values = {
        "DATABASE_URL": "postgresql+psycopg://app:password@database/app",
        "REDIS_URL": "redis://cache:6379/0",
        "SECRET_KEY": "a-production-secret",
        "RESEND_API_KEY": "a-resend-key",
        "MAIL_FROM": "ReviewCourier <hello@example.com>",
        "PUBLIC_BASE_URL": "https://reviews.example.com",
    }
    for name, value in values.items():
        monkeypatch.setenv(name, value)

    app = create_app("production")

    assert app.config["SESSION_COOKIE_SECURE"] is True
    assert app.config["REMEMBER_COOKIE_SECURE"] is True
    assert app.config["EXPOSE_VERIFICATION_CODE"] is False
    response = app.test_client().get("/health/live")
    assert response.headers["Strict-Transport-Security"].startswith("max-age=31536000")
