from app.tasks.celery_app import celery_app


@celery_app.task(  # pyright: ignore[reportUnknownMemberType, reportUntypedFunctionDecorator]
    name="app.tasks.system.ping"
)
def ping() -> str:
    """Small diagnostic task for validating worker connectivity."""
    return "pong"
