# pyright: reportUntypedFunctionDecorator=false
# pyright: reportUnknownMemberType=false

from typing import cast
from uuid import UUID

from flask import current_app

from app.auth.models import User
from app.auth.notifier import ResendVerificationNotifier
from app.auth.service import issue_verification_challenge
from app.extensions import get_db_session
from app.tasks.celery_app import celery_app


def _required_config(name: str) -> str:
    value = cast(object, current_app.config[name])
    if not isinstance(value, str) or not value:
        raise RuntimeError(f"{name} must be configured")
    return value


@celery_app.task(name="app.tasks.email.send_verification_email", ignore_result=True)
def send_verification_email(user_id: str) -> str:
    session = get_db_session()
    user = session.get(User, UUID(user_id))
    if user is None:
        return "missing"
    if user.is_verified:
        return "already_verified"

    issue = issue_verification_challenge(
        session,
        user,
        _required_config("SECRET_KEY"),
    )
    notifier = ResendVerificationNotifier(
        api_key=_required_config("RESEND_API_KEY"),
        sender=_required_config("MAIL_FROM"),
        public_base_url=_required_config("PUBLIC_BASE_URL"),
    )
    notifier.send(
        user.email,
        issue.code,
        idempotency_key=f"email-verification-{issue.challenge_id}",
    )
    return "sent"
