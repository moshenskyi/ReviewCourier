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
