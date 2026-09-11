from collections.abc import Mapping
from typing import cast

from flask import Flask

from app.tasks.celery_app import create_celery_app


def test_celery_uses_flask_test_configuration(app: Flask) -> None:
    celery = create_celery_app(app)
    config = cast(
        Mapping[str, object],
        celery.conf,  # pyright: ignore[reportUnknownMemberType]
    )

    assert config["task_always_eager"] is True
    assert config["task_eager_propagates"] is True
    assert config["task_serializer"] == "json"
    assert config["accept_content"] == ["json"]
    beat_schedule = cast(Mapping[str, Mapping[str, object]], config["beat_schedule"])
    assert beat_schedule["poll-due-apps-every-minute"]["task"] == (
        "app.tasks.polling.schedule_due_apps"
    )
    assert beat_schedule["deliver-due-notifications-every-minute"]["task"] == (
        "app.tasks.delivery.schedule_due_deliveries"
    )
