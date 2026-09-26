import pytest

from app import create_app
from app.security.credentials import CredentialEncryptionError


def test_factory_uses_test_profile() -> None:
    app = create_app("test")

    assert app.config["TESTING"] is True
    assert app.config["ENVIRONMENT"] == "test"
    assert app.config["SESSION_COOKIE_SECURE"] is False


def test_unknown_profile_is_rejected() -> None:
    with pytest.raises(ValueError, match="Unknown configuration profile"):
        create_app("preview")


def test_hosting_postgres_url_uses_psycopg_driver(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql://user:password@db.internal:5432/reviews")

    app = create_app("local")

    assert app.config["SQLALCHEMY_DATABASE_URI"] == (
        "postgresql+psycopg://user:password@db.internal:5432/reviews"
    )


def test_factory_rejects_invalid_credential_encryption_key() -> None:
    with pytest.raises(CredentialEncryptionError):
        create_app("test", {"CREDENTIAL_ENCRYPTION_KEYS": "1:dG9vLXNob3J0"})


def test_factory_rejects_invalid_telegram_webhook_secret() -> None:
    with pytest.raises(RuntimeError, match="TELEGRAM_WEBHOOK_SECRET"):
        create_app("test", {"TELEGRAM_WEBHOOK_SECRET": "spaces are not allowed"})


@pytest.mark.parametrize("profile", ["production", "staging"])
def test_deployed_profiles_require_explicit_secrets(
    monkeypatch: pytest.MonkeyPatch, profile: str
) -> None:
    for variable in ("DATABASE_URL", "REDIS_URL", "SECRET_KEY"):
        monkeypatch.delenv(variable, raising=False)

    with pytest.raises(RuntimeError, match="DATABASE_URL, REDIS_URL, SECRET_KEY"):
        create_app(profile)


@pytest.mark.parametrize("profile", ["production", "staging"])
def test_deployed_profiles_enable_secure_browser_controls(
    monkeypatch: pytest.MonkeyPatch, profile: str
) -> None:
    values = {
        "DATABASE_URL": "postgresql+psycopg://app:password@database/app",
        "REDIS_URL": "redis://cache:6379/0",
        "SECRET_KEY": "a-production-secret",
        "RESEND_API_KEY": "a-resend-key",
        "MAIL_FROM": "ReviewCourier <hello@example.com>",
        "PUBLIC_BASE_URL": "https://reviews.example.com",
        "GOOGLE_PLAY_CLIENT_ID": "google-client-id",
        "GOOGLE_PLAY_CLIENT_SECRET": "google-client-secret",
        "SLACK_CLIENT_ID": "slack-client-id",
        "SLACK_CLIENT_SECRET": "slack-client-secret",
        "TELEGRAM_BOT_TOKEN": "123456:test-token",
        "TELEGRAM_BOT_USERNAME": "reviewcourier_test_bot",
        "TELEGRAM_WEBHOOK_SECRET": "telegram-webhook-secret",
        "CREDENTIAL_ENCRYPTION_KEYS": ("1:cmV2aWV3Y291cmllci1sb2NhbC1rZXktMzJieXRlcyE="),
    }
    for name, value in values.items():
        monkeypatch.setenv(name, value)

    app = create_app(profile)

    assert app.config["ENVIRONMENT"] == profile
    assert app.config["DEPLOYED_ENVIRONMENT"] is True
    assert app.config["SESSION_COOKIE_SECURE"] is True
    assert app.config["REMEMBER_COOKIE_SECURE"] is True
    assert app.config["EXPOSE_VERIFICATION_CODE"] is False
    response = app.test_client().get("/health/live")
    assert response.headers["Strict-Transport-Security"].startswith("max-age=31536000")
