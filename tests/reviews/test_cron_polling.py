from collections.abc import Callable, Generator
from contextlib import contextmanager
from datetime import UTC, datetime
from uuid import uuid4

from flask import Flask
from pytest import MonkeyPatch
from werkzeug.test import TestResponse

from app.apps.domain import AppStatus
from app.apps.models import MobileApp
from app.extensions import db, get_db_session
from app.providers.domain import ProviderType
from app.providers.errors import TransientProviderError
from app.providers.google_play.schemas import OAuthCredential, ReviewsListResponse
from app.providers.service import connect_google_play, credential_cipher_from_config
from app.reviews.models import PollingExecution, Review
from app.workspaces.models import Workspace

Signup = Callable[..., TestResponse]


class StaticTokenRefresher:
    def refresh(self, refresh_token: str) -> OAuthCredential:
        raise AssertionError(f"unexpected token refresh for {refresh_token}")


class AppAwareReviewsClient:
    def __init__(self, failing_package: str | None = None) -> None:
        self.failing_package = failing_package

    def list_reviews(
        self,
        access_token: str,
        package_name: str,
        *,
        page_token: str | None = None,
        max_results: int = 100,
    ) -> ReviewsListResponse:
        assert access_token == "access-secret"
        assert page_token is None
        assert max_results == 100
        if package_name == self.failing_package:
            raise TransientProviderError("provider detail", code="provider_timeout")
        return ReviewsListResponse.model_validate(
            {
                "reviews": [
                    {
                        "reviewId": f"review-{package_name}",
                        "authorName": "Reviewer",
                        "comments": [
                            {
                                "userComment": {
                                    "text": "Useful app",
                                    "starRating": 5,
                                    "reviewerLanguage": "en",
                                    "lastModified": {
                                        "seconds": "1700000000",
                                        "nanos": 0,
                                    },
                                }
                            }
                        ],
                    }
                ]
            }
        )


def _connected_apps(app: Flask, signup: Signup, *packages: str) -> list[MobileApp]:
    signup()
    workspace = db.session.scalar(db.select(Workspace))
    assert workspace is not None
    connection = connect_google_play(
        get_db_session(),
        workspace.id,
        {
            "access_token": "access-secret",
            "refresh_token": "refresh-secret",
            "expires_at": 4_000_000_000,
            "scope": "openid email https://www.googleapis.com/auth/androidpublisher",
            "userinfo": {
                "sub": "account-123",
                "email": "owner@example.com",
                "email_verified": True,
            },
        },
        credential_cipher_from_config(app.config),
    )
    mobile_apps: list[MobileApp] = []
    for package in packages:
        mobile_app = MobileApp()
        mobile_app.id = uuid4()
        mobile_app.workspace_id = workspace.id
        mobile_app.provider_connection_id = connection.id
        mobile_app.provider = ProviderType.GOOGLE_PLAY.value
        mobile_app.package_name = package
        mobile_app.display_name = package
        mobile_app.status = AppStatus.CONNECTED.value
        mobile_app.poll_frequency_minutes = 60
        mobile_app.next_poll_at = None
        db.session.add(mobile_app)
        mobile_apps.append(mobile_app)
    db.session.commit()
    return mobile_apps


def test_cron_command_polls_due_apps_and_second_run_is_idempotent(
    app: Flask, signup: Signup, monkeypatch: MonkeyPatch
) -> None:
    from app.reviews import cron

    with app.app_context():
        mobile_app = _connected_apps(app, signup, "com.example.cron")[0]
        mobile_app_id = mobile_app.id

    def reviews_client(_app: Flask) -> AppAwareReviewsClient:
        return AppAwareReviewsClient()

    def token_client(_app: Flask) -> StaticTokenRefresher:
        return StaticTokenRefresher()

    monkeypatch.setattr(cron, "get_reviews_client", reviews_client)
    monkeypatch.setattr(cron, "get_token_client", token_client)
    monkeypatch.setattr(cron, "_dispatch_due_deliveries", lambda: None)

    first = app.test_cli_runner().invoke(args=["poll-reviews"])

    assert first.exit_code == 0
    assert "apps_processed=1 reviews_discovered=1 failures=0" in first.output
    with app.app_context():
        assert db.session.scalar(db.select(db.func.count()).select_from(Review)) == 1
        stored_app = db.session.get(MobileApp, mobile_app_id)
        assert stored_app is not None
        stored_app.next_poll_at = datetime.now(UTC)
        db.session.commit()

    second = app.test_cli_runner().invoke(args=["poll-reviews"])

    assert second.exit_code == 0
    assert "apps_processed=1 reviews_discovered=0 failures=0" in second.output
    with app.app_context():
        assert db.session.scalar(db.select(db.func.count()).select_from(Review)) == 1
        executions = list(db.session.scalars(db.select(PollingExecution)))
        assert len(executions) == 2
        assert all(execution.status == "completed" for execution in executions)


def test_cron_failure_for_one_app_does_not_stop_other_apps(
    app: Flask, signup: Signup, monkeypatch: MonkeyPatch
) -> None:
    from app.reviews import cron

    with app.app_context():
        _connected_apps(app, signup, "com.example.fail", "com.example.healthy")

    def reviews_client(_app: Flask) -> AppAwareReviewsClient:
        return AppAwareReviewsClient(failing_package="com.example.fail")

    def token_client(_app: Flask) -> StaticTokenRefresher:
        return StaticTokenRefresher()

    monkeypatch.setattr(cron, "get_reviews_client", reviews_client)
    monkeypatch.setattr(cron, "get_token_client", token_client)
    monkeypatch.setattr(cron, "_dispatch_due_deliveries", lambda: None)

    result = app.test_cli_runner().invoke(args=["poll-reviews"])

    assert result.exit_code == 0
    assert "apps_processed=2 reviews_discovered=1 failures=1" in result.output
    with app.app_context():
        execution = db.session.scalar(db.select(PollingExecution))
        assert execution is not None
        assert execution.status == "completed"
        assert execution.failures == 1


def test_cron_command_skips_an_overlapping_run(app: Flask, monkeypatch: MonkeyPatch) -> None:
    from app.reviews import cron

    @contextmanager
    def unavailable_lock() -> Generator[bool]:
        yield False

    monkeypatch.setattr(cron, "_polling_lock", unavailable_lock)

    result = app.test_cli_runner().invoke(args=["poll-reviews"])

    assert result.exit_code == 0
    assert "status=skipped" in result.output
    with app.app_context():
        assert db.session.scalar(db.select(db.func.count()).select_from(PollingExecution)) == 0


def test_cron_command_returns_nonzero_and_records_unexpected_failure(
    app: Flask, monkeypatch: MonkeyPatch
) -> None:
    from app.reviews import cron

    def fail_job(_app: Flask, _session: object) -> None:
        raise RuntimeError("unexpected")

    monkeypatch.setattr(cron, "_process_due_apps", fail_job)

    result = app.test_cli_runner().invoke(args=["poll-reviews"])

    assert result.exit_code != 0
    with app.app_context():
        execution = db.session.scalar(db.select(PollingExecution))
        assert execution is not None
        assert execution.status == "failed"
        assert execution.finished_at is not None
        assert "RuntimeError" not in (execution.error_message or "")
