from collections.abc import Mapping
from typing import Any

from flask import Flask, Response
from flask_wtf.csrf import CSRFError
from werkzeug.middleware.proxy_fix import ProxyFix

from app.admin.routes import admin
from app.apps.routes import apps
from app.auth.login import init_login_manager
from app.auth.routes import auth
from app.commands import init_commands
from app.config import load_config, validate_telegram_config
from app.dashboard.routes import dashboard
from app.destinations import models as destination_models
from app.destinations.routes import destinations
from app.destinations.slack_oauth import init_slack_oauth
from app.extensions import csrf, db, limiter, login_manager, redis_store
from app.health.routes import health
from app.main.routes import main
from app.providers.google_play.oauth import init_google_oauth
from app.providers.service import credential_cipher_from_config
from app.reviews import models as review_models


def create_app(
    profile: str | None = None,
    config_overrides: Mapping[str, Any] | None = None,
) -> Flask:
    """Create and configure a ReviewCourier Flask application."""
    _ = review_models  # Import registers review tables and ORM relationships with SQLAlchemy.
    _ = destination_models  # Import registers destination and delivery ORM tables.
    app = Flask(__name__)
    app.config.from_mapping(load_config(profile))

    if config_overrides:
        app.config.from_mapping(config_overrides)

    validate_telegram_config(app.config)
    credential_cipher_from_config(app.config)

    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)
    db.init_app(app)
    redis_store.init_app(app)
    csrf.init_app(app)  # pyright: ignore[reportUnknownMemberType]
    login_manager.init_app(app)  # pyright: ignore[reportUnknownMemberType]
    limiter.init_app(app)
    init_login_manager()
    init_google_oauth(app)
    init_slack_oauth(app)
    init_commands(app)
    app.register_blueprint(main)
    app.register_blueprint(auth)
    app.register_blueprint(dashboard)
    app.register_blueprint(destinations)
    app.register_blueprint(apps)
    app.register_blueprint(admin)
    app.register_blueprint(health)
    _register_error_handlers(app)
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
        if app.config["DEPLOYED_ENVIRONMENT"]:
            response.headers.setdefault(
                "Strict-Transport-Security", "max-age=31536000; includeSubDomains"
            )
        return response


def _register_error_handlers(app: Flask) -> None:
    @app.errorhandler(CSRFError)
    def handle_csrf_error(_error: CSRFError) -> tuple[str, int]:
        from flask import render_template

        return render_template("errors/csrf.html"), 400

    @app.errorhandler(429)
    def handle_rate_limit(_error: Exception) -> tuple[str, int]:
        from flask import render_template

        return render_template("errors/rate_limit.html"), 429
