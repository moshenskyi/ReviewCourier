from flask.testing import FlaskClient
from pytest import MonkeyPatch

from app.health import routes


def test_liveness_is_dependency_free(client: FlaskClient) -> None:
    response = client.get("/health/live")

    assert response.status_code == 200
    assert response.json == {"status": "alive"}
    assert response.headers["X-Content-Type-Options"] == "nosniff"


def test_readiness_reports_healthy_dependencies(
    client: FlaskClient, monkeypatch: MonkeyPatch
) -> None:
    monkeypatch.setattr(routes, "_check_postgres", lambda: None)
    monkeypatch.setattr(routes, "_check_redis", lambda: None)

    response = client.get("/health/ready")

    assert response.status_code == 200
    assert response.json == {
        "status": "ready",
        "checks": {"postgres": "ok", "redis": "ok"},
    }


def test_readiness_returns_503_without_leaking_error(
    client: FlaskClient, monkeypatch: MonkeyPatch
) -> None:
    def fail() -> None:
        raise RuntimeError("sensitive connection details")

    monkeypatch.setattr(routes, "_check_postgres", fail)
    monkeypatch.setattr(routes, "_check_redis", lambda: None)

    response = client.get("/health/ready")

    assert response.status_code == 503
    assert response.json == {
        "status": "not_ready",
        "checks": {"postgres": "unavailable", "redis": "ok"},
    }
    assert b"sensitive connection details" not in response.data
