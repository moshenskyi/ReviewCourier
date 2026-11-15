import os
import re
from collections.abc import Mapping
from typing import Any

_DEPLOYED_PROFILES = {"production", "staging"}
_PROFILES = {"local", "test", *_DEPLOYED_PROFILES}
_LOCAL_ENCRYPTION_KEYS = "1:cmV2aWV3Y291cmllci1sb2NhbC1rZXktMzJieXRlcyE="


def load_config(profile: str | None = None) -> dict[str, Any]:
    """Load one explicit configuration profile from environment variables."""
    selected_profile = profile or os.getenv("REVIEWCOURIER_ENV", "local")
    if selected_profile not in _PROFILES:
        choices = ", ".join(sorted(_PROFILES))
        raise ValueError(f"Unknown configuration profile {selected_profile!r}; choose {choices}")

    if selected_profile == "test":
        database_url = os.getenv("DATABASE_URL", "sqlite+pysqlite:///:memory:")
        redis_url = os.getenv("REDIS_URL", "redis://localhost:6379/1")
        secret_key = os.getenv("SECRET_KEY", "test-only-secret-key")
    else:
        database_url = os.getenv(
            "DATABASE_URL",
            "postgresql+psycopg://reviewcourier:reviewcourier@localhost:5432/reviewcourier",
        )
        redis_url = os.getenv("REDIS_URL", "redis://localhost:6379/0")
        secret_key = os.getenv("SECRET_KEY")
        if selected_profile == "local" and not secret_key:
            secret_key = "local-development-only-change-me"

    database_url = _normalize_database_url(database_url)

    is_deployed = selected_profile in _DEPLOYED_PROFILES

    if is_deployed:
        missing = [
            name
            for name, value in {
                "DATABASE_URL": os.getenv("DATABASE_URL"),
                "REDIS_URL": os.getenv("REDIS_URL"),
                "SECRET_KEY": secret_key,
                "RESEND_API_KEY": os.getenv("RESEND_API_KEY"),
                "MAIL_FROM": os.getenv("MAIL_FROM"),
                "PUBLIC_BASE_URL": os.getenv("PUBLIC_BASE_URL"),
                "GOOGLE_PLAY_CLIENT_ID": os.getenv("GOOGLE_PLAY_CLIENT_ID"),
                "GOOGLE_PLAY_CLIENT_SECRET": os.getenv("GOOGLE_PLAY_CLIENT_SECRET"),
                "SLACK_CLIENT_ID": os.getenv("SLACK_CLIENT_ID"),
                "SLACK_CLIENT_SECRET": os.getenv("SLACK_CLIENT_SECRET"),
                "CREDENTIAL_ENCRYPTION_KEYS": os.getenv("CREDENTIAL_ENCRYPTION_KEYS"),
                "TELEGRAM_BOT_TOKEN": os.getenv("TELEGRAM_BOT_TOKEN"),
                "TELEGRAM_BOT_USERNAME": os.getenv("TELEGRAM_BOT_USERNAME"),
                "TELEGRAM_WEBHOOK_SECRET": os.getenv("TELEGRAM_WEBHOOK_SECRET"),
            }.items()
            if not value
        ]
        if missing:
            raise RuntimeError(
                "Deployed configuration is missing required environment variables: "
                + ", ".join(missing)
            )

    broker_url = os.getenv("CELERY_BROKER_URL", redis_url)
    celery_config: dict[str, Any] = {
        "broker_url": broker_url,
        "broker_connection_retry_on_startup": True,
        "task_acks_late": True,
        "task_reject_on_worker_lost": True,
        "task_serializer": "json",
        "accept_content": ["json"],
        "result_backend": None,
        "timezone": "UTC",
        "enable_utc": True,
        "worker_prefetch_multiplier": 1,
    }
    if selected_profile == "test":
        celery_config.update(task_always_eager=True, task_eager_propagates=True)

    config: dict[str, Any] = {
        "ENVIRONMENT": selected_profile,
        "DEPLOYED_ENVIRONMENT": is_deployed,
        "TESTING": selected_profile == "test",
        "DEBUG": selected_profile == "local",
        "SECRET_KEY": secret_key,
        "SQLALCHEMY_DATABASE_URI": database_url,
        "SQLALCHEMY_TRACK_MODIFICATIONS": False,
        "REDIS_URL": redis_url,
        "CELERY": celery_config,
        "SESSION_COOKIE_HTTPONLY": True,
        "SESSION_COOKIE_SAMESITE": "Lax",
        "SESSION_COOKIE_SECURE": is_deployed,
        "MAX_CONTENT_LENGTH": 1 * 1024 * 1024,
        "WTF_CSRF_TIME_LIMIT": 3600,
        "RATELIMIT_ENABLED": selected_profile != "test",
        "RATELIMIT_STORAGE_URI": "memory://" if selected_profile == "test" else redis_url,
        "RATELIMIT_STRATEGY": "fixed-window",
        "MAIL_DELIVERY_MODE": "resend" if is_deployed else "development",
        "RESEND_API_KEY": os.getenv("RESEND_API_KEY"),
        "MAIL_FROM": os.getenv("MAIL_FROM", "ReviewCourier <onboarding@example.invalid>"),
        "PUBLIC_BASE_URL": os.getenv("PUBLIC_BASE_URL", "http://localhost:8080"),
        "GOOGLE_PLAY_CLIENT_ID": os.getenv("GOOGLE_PLAY_CLIENT_ID", ""),
        "GOOGLE_PLAY_CLIENT_SECRET": os.getenv("GOOGLE_PLAY_CLIENT_SECRET", ""),
        "SLACK_CLIENT_ID": os.getenv("SLACK_CLIENT_ID", ""),
        "SLACK_CLIENT_SECRET": os.getenv("SLACK_CLIENT_SECRET", ""),
        "TELEGRAM_BOT_TOKEN": os.getenv("TELEGRAM_BOT_TOKEN", ""),
        "TELEGRAM_BOT_USERNAME": os.getenv("TELEGRAM_BOT_USERNAME", ""),
        "TELEGRAM_WEBHOOK_SECRET": os.getenv("TELEGRAM_WEBHOOK_SECRET", ""),
        "REVIEW_CARD_RENDER_LOCK_SECONDS": int(os.getenv("REVIEW_CARD_RENDER_LOCK_SECONDS", "60")),
        "REVIEW_CARD_RENDER_WAIT_SECONDS": int(os.getenv("REVIEW_CARD_RENDER_WAIT_SECONDS", "3")),
        "CREDENTIAL_ENCRYPTION_KEYS": os.getenv(
            "CREDENTIAL_ENCRYPTION_KEYS", _LOCAL_ENCRYPTION_KEYS
        ),
        "CREDENTIAL_ENCRYPTION_ACTIVE_VERSION": int(
            os.getenv("CREDENTIAL_ENCRYPTION_ACTIVE_VERSION", "1")
        ),
        "EXPOSE_VERIFICATION_CODE": not is_deployed,
        "INTERNAL_ADMIN_EMAILS": tuple(
            email.strip().casefold()
            for email in os.getenv("INTERNAL_ADMIN_EMAILS", "").split(",")
            if email.strip()
        ),
        "SESSION_COOKIE_NAME": "reviewcourier_session",
        "REMEMBER_COOKIE_HTTPONLY": True,
        "REMEMBER_COOKIE_SAMESITE": "Lax",
        "REMEMBER_COOKIE_SECURE": is_deployed,
    }
    if not database_url.startswith("sqlite"):
        config["SQLALCHEMY_ENGINE_OPTIONS"] = {"pool_pre_ping": True}
    validate_telegram_config(config)
    validate_review_card_config(config)
    return config


def validate_telegram_config(config: Mapping[str, Any]) -> None:
    token = config["TELEGRAM_BOT_TOKEN"]
    username = config["TELEGRAM_BOT_USERNAME"]
    webhook_secret = config["TELEGRAM_WEBHOOK_SECRET"]
    if token and (not isinstance(token, str) or len(token) > 256):
        raise RuntimeError("TELEGRAM_BOT_TOKEN is invalid.")
    if username and (
        not isinstance(username, str) or re.fullmatch(r"@?[A-Za-z0-9_]{5,64}", username) is None
    ):
        raise RuntimeError("TELEGRAM_BOT_USERNAME is invalid.")
    if webhook_secret and (
        not isinstance(webhook_secret, str)
        or re.fullmatch(r"[A-Za-z0-9_-]{1,256}", webhook_secret) is None
    ):
        raise RuntimeError("TELEGRAM_WEBHOOK_SECRET is invalid.")


def validate_review_card_config(config: Mapping[str, Any]) -> None:
    lock_seconds = config["REVIEW_CARD_RENDER_LOCK_SECONDS"]
    wait_seconds = config["REVIEW_CARD_RENDER_WAIT_SECONDS"]
    if not isinstance(lock_seconds, int) or not 60 <= lock_seconds <= 300:
        raise RuntimeError("REVIEW_CARD_RENDER_LOCK_SECONDS must be between 60 and 300.")
    if not isinstance(wait_seconds, int) or not 0 <= wait_seconds <= 30:
        raise RuntimeError("REVIEW_CARD_RENDER_WAIT_SECONDS must be between 0 and 30.")


def _normalize_database_url(database_url: str) -> str:
    """Select the installed Psycopg 3 driver for hosting-provider PostgreSQL URLs."""
    for scheme in ("postgres://", "postgresql://"):
        if database_url.startswith(scheme):
            return "postgresql+psycopg://" + database_url.removeprefix(scheme)
    return database_url
