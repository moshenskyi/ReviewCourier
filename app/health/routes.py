from collections.abc import Callable

from flask import Blueprint, Response, current_app, jsonify
from sqlalchemy import text

from app.extensions import db, redis_store

health = Blueprint("health", __name__, url_prefix="/health")


def _check_postgres() -> None:
    db.session.execute(text("SELECT 1"))


def _check_redis() -> None:
    redis_store.get_client().ping()


@health.get("/live")
def live() -> Response:
    return jsonify(status="alive")


@health.get("/ready")
def ready() -> tuple[Response, int] | Response:
    checks: tuple[tuple[str, Callable[[], None]], ...] = (
        ("postgres", _check_postgres),
        ("redis", _check_redis),
    )
    results: dict[str, str] = {}
    is_ready = True

    for name, check in checks:
        try:
            check()
            results[name] = "ok"
        except Exception:
            current_app.logger.warning("Readiness check failed for %s", name, exc_info=True)
            results[name] = "unavailable"
            is_ready = False

    payload = jsonify(status="ready" if is_ready else "not_ready", checks=results)
    return payload if is_ready else (payload, 503)
