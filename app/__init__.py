from collections.abc import Mapping
from typing import Any

from flask import Flask, Response

from app.config import load_config
from app.extensions import db, redis_store
from app.health.routes import health


def create_app(
    profile: str | None = None,
    config_overrides: Mapping[str, Any] | None = None,
) -> Flask:
    """Create and configure a ReviewCourier Flask application."""
    app = Flask(__name__)
    app.config.from_mapping(load_config(profile))

    if config_overrides:
        app.config.from_mapping(config_overrides)

    db.init_app(app)
    redis_store.init_app(app)
    app.register_blueprint(health)
    _register_security_headers(app)

    return app


def _register_security_headers(app: Flask) -> None:
    @app.after_request
    def add_security_headers(response: Response) -> Response:
        response.headers.setdefault(
            "Content-Security-Policy",
            "default-src 'self'; object-src 'none'; base-uri 'self'; frame-ancestors 'none'",
        )
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault(
            "Permissions-Policy", "camera=(), geolocation=(), microphone=()"
        )
        if app.config["ENVIRONMENT"] == "production":
            response.headers.setdefault(
                "Strict-Transport-Security", "max-age=31536000; includeSubDomains"
            )
        return response
