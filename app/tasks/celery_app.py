# pyright: reportUnknownArgumentType=false, reportUnknownMemberType=false
# pyright: reportUnknownVariableType=false

from typing import Any

from celery import Celery, Task
from flask import Flask

from app import create_app


def create_celery_app(app: Flask | None = None) -> Celery:
    """Create a Celery application sharing Flask configuration and context."""
    flask_app = app or create_app()
    celery = Celery(
        flask_app.import_name,
        include=["app.tasks.system", "app.tasks.email", "app.tasks.polling", "app.tasks.delivery"],
    )
    celery.config_from_object(flask_app.config["CELERY"])
    celery.set_default()

    class FlaskTask(Task):
        abstract = True

        def __call__(self, *args: Any, **kwargs: Any) -> Any:
            with flask_app.app_context():
                return self.run(*args, **kwargs)

    celery.Task = FlaskTask
    celery.autodiscover_tasks(["app.tasks"])
    return celery


celery_app = create_celery_app()
