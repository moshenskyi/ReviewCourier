# pyright: reportUntypedFunctionDecorator=false
# pyright: reportUnknownMemberType=false

from datetime import UTC
from typing import cast
from uuid import UUID

from celery.exceptions import SoftTimeLimitExceeded
from flask import current_app

from app.auth.models import User
from app.auth.notifier import ResendVerificationNotifier
from app.auth.repository import AuthRepository
from app.auth.service import issue_verification_challenge, password_reset_token
from app.clock import utc_now
from app.destinations.domain import EmailMessage
from app.destinations.email import get_email_client
from app.destinations.errors import PermanentDestinationError, TransientDestinationError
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


@celery_app.task(
    name="app.tasks.email.send_password_reset_email",
    ignore_result=True,
    autoretry_for=(TransientDestinationError, SoftTimeLimitExceeded),
    retry_backoff=30,
    retry_backoff_max=120,
    retry_jitter=True,
    max_retries=3,
    soft_time_limit=20,
    time_limit=25,
)
def send_password_reset_email(challenge_id_value: str) -> str:
    auth = AuthRepository(get_db_session())
    challenge_id = UUID(challenge_id_value)
    challenge = auth.get_reset_challenge(challenge_id)
    if challenge is None:
        return "stale"
    user_id = challenge.user_id
    if auth.lock_user(user_id) is None:
        auth.rollback()
        return "stale"
    challenge = auth.get_reset_challenge(challenge_id)
    if (
        challenge is None
        or challenge.sent_at is not None
        or challenge.expires_at.replace(tzinfo=UTC) <= utc_now()
        or challenge.attempt_count >= 4
    ):
        auth.rollback()
        return "stale"
    challenge.attempt_count += 1
    # Persist the attempt before network I/O, including worker loss or hard timeouts.
    auth.commit()
    user = auth.lock_user(user_id)
    challenge = auth.get_reset_challenge(challenge_id)
    if (
        user is None
        or challenge is None
        or challenge.sent_at is not None
        or challenge.expires_at.replace(tzinfo=UTC) <= utc_now()
    ):
        auth.rollback()
        return "stale"
    token = password_reset_token(_required_config("SECRET_KEY"), challenge_id)
    base_url = _required_config("PUBLIC_BASE_URL").rstrip("/")
    message = EmailMessage(
        email=user.email,
        subject="Reset your ReviewCourier password",
        text=(
            f"Reset your ReviewCourier password at {base_url}/auth/reset-password#token={token}\n\n"
            "This link expires 30 minutes after your request and can be used once. "
            "If you did not request this, you can ignore this email."
        ),
        idempotency_key=f"password-reset-{challenge_id}",
    )
    try:
        get_email_client(current_app).send(message)
    except PermanentDestinationError:
        challenge.attempt_count = 4
        auth.commit()
        current_app.logger.warning("Password reset email rejected by provider")
        return "failed"
    except (TransientDestinationError, SoftTimeLimitExceeded):
        auth.rollback()
        raise
    challenge.sent_at = utc_now()
    auth.commit()
    return "sent"
