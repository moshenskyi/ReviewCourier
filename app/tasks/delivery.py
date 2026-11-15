# pyright: reportUnknownMemberType=false, reportUntypedFunctionDecorator=false

from contextlib import suppress
from datetime import timedelta
from random import SystemRandom
from typing import Any, cast
from uuid import UUID

from celery import Task
from celery.exceptions import SoftTimeLimitExceeded
from flask import current_app
from sqlalchemy.orm import Session

from app.clock import utc_now
from app.destinations.domain import DeliveryResult, EmailMessage, TelegramMessage
from app.destinations.email import get_email_client
from app.destinations.errors import (
    DestinationError,
    DestinationImageRejectedError,
    DestinationRateLimitedError,
    PermanentDestinationError,
    TransientDestinationError,
)
from app.destinations.models import Delivery
from app.destinations.repository import DeliveryRepository
from app.destinations.service import (
    prepare_claimed_delivery,
    prepare_claimed_external_delivery,
    prepare_claimed_slack_delivery,
    record_delivery_failure,
    record_delivery_success,
    record_telegram_presentation,
)
from app.destinations.slack import get_slack_client
from app.destinations.telegram import TelegramClient, get_telegram_client
from app.destinations.webhook import get_webhook_client
from app.extensions import get_db_session
from app.providers.service import credential_cipher_from_config
from app.rendering.domain import CardFallbackReason
from app.rendering.review_card import ReviewCardRenderError, get_review_card_renderer
from app.security.credentials import CredentialEncryptionError
from app.tasks.celery_app import celery_app

_LEASE_DURATION = timedelta(minutes=5)
_SCHEDULER_BATCH_SIZE = 100
_MAX_ATTEMPTS = 4


@celery_app.task(name="app.tasks.delivery.schedule_due_deliveries", ignore_result=True)
def schedule_due_deliveries() -> int:
    repository = DeliveryRepository(get_db_session())
    claims = repository.claim_due(
        utc_now(), limit=_SCHEDULER_BATCH_SIZE, lease_duration=_LEASE_DURATION
    )
    dispatched = 0
    for claim in claims:
        try:
            destination_type = repository.get_type_for_delivery(claim.delivery_id)
            task = {
                "telegram": deliver_telegram,
                "slack": deliver_slack,
                "email": deliver_external,
                "webhook": deliver_external,
            }[destination_type or ""]
            cast(Any, task).apply_async(args=(str(claim.delivery_id), str(claim.lease_token)))
        except Exception:
            repository.release_claim(claim.delivery_id, claim.lease_token)
        else:
            dispatched += 1
    if dispatched == _SCHEDULER_BATCH_SIZE:
        # Rows remain durable and can be recovered by the next scheduler kick.
        with suppress(Exception):
            cast(Any, schedule_due_deliveries).apply_async()
    return dispatched


@celery_app.task(
    bind=True,
    name="app.tasks.delivery.deliver_telegram",
    max_retries=_MAX_ATTEMPTS - 1,
    soft_time_limit=40,
    time_limit=45,
    ignore_result=True,
)
def deliver_telegram(task: Task, delivery_id_value: str, lease_token_value: str) -> dict[str, str]:
    delivery_id = UUID(delivery_id_value)
    lease_token = UUID(lease_token_value)
    session = get_db_session()
    now = utc_now()
    try:
        message = prepare_claimed_delivery(
            session,
            delivery_id,
            lease_token,
            credential_cipher_from_config(current_app.config),
            now=now,
        )
        if message is None:
            return {"status": "stale"}
        telegram = get_telegram_client(current_app)
        result = _send_telegram_notification(session, delivery_id, lease_token, telegram, message)
        if result is None:
            return {"status": "stale"}
    except CredentialEncryptionError:
        error = PermanentDestinationError(
            "Stored Telegram configuration could not be read.",
            code="credential_decryption_failed",
        )
        record_delivery_failure(
            session, delivery_id, lease_token, error, now=utc_now(), retry_in=None
        )
        return {"status": "failed"}
    except (DestinationError, SoftTimeLimitExceeded) as error:
        if isinstance(error, SoftTimeLimitExceeded):
            error = TransientDestinationError("Delivery timed out.", code="delivery_timeout")
        retry_in = _retry_delay(session, delivery_id, error)
        record_delivery_failure(
            session, delivery_id, lease_token, error, now=utc_now(), retry_in=retry_in
        )
        if retry_in is None:
            return {"status": "failed"}
        raise task.retry(exc=error, countdown=retry_in.total_seconds()) from error
    record_delivery_success(
        session,
        delivery_id,
        lease_token,
        result.provider_message_id,
        now=utc_now(),
    )
    return {"status": "delivered"}


def _send_telegram_notification(
    session: Session,
    delivery_id: UUID,
    lease_token: UUID,
    telegram: TelegramClient,
    message: TelegramMessage,
) -> DeliveryResult | None:
    fallback_reason = message.fallback_reason
    if message.review_card is not None:
        try:
            photo = get_review_card_renderer(current_app).render_png(message.review_card)
            if not record_telegram_presentation(session, delivery_id, lease_token, None):
                return None
            return telegram.send_photo(message.chat_id, photo)
        except ReviewCardRenderError as error:
            fallback_reason = error.reason
        except DestinationImageRejectedError as error:
            fallback_reason = (
                CardFallbackReason.INVALID_IMAGE
                if error.code == "telegram_invalid_photo"
                else CardFallbackReason.IMAGE_REJECTED
            )
    assert fallback_reason is not None
    if not record_telegram_presentation(session, delivery_id, lease_token, fallback_reason):
        return None
    current_app.logger.info("Telegram text fallback. reason=%s", fallback_reason.value)
    return telegram.send_message(message.chat_id, message.text)


@celery_app.task(
    bind=True,
    name="app.tasks.delivery.deliver_slack",
    max_retries=_MAX_ATTEMPTS - 1,
    ignore_result=True,
)
def deliver_slack(task: Task, delivery_id_value: str, lease_token_value: str) -> dict[str, str]:
    delivery_id = UUID(delivery_id_value)
    lease_token = UUID(lease_token_value)
    session = get_db_session()
    now = utc_now()
    try:
        message = prepare_claimed_slack_delivery(
            session,
            delivery_id,
            lease_token,
            credential_cipher_from_config(current_app.config),
            now=now,
        )
        if message is None:
            return {"status": "stale"}
        result = get_slack_client(current_app).send_message(message.webhook_url, message.text)
    except CredentialEncryptionError:
        error = PermanentDestinationError(
            "Stored Slack configuration could not be read.",
            code="credential_decryption_failed",
        )
        record_delivery_failure(session, delivery_id, lease_token, error, now=now, retry_in=None)
        return {"status": "failed"}
    except DestinationError as error:
        retry_in = _retry_delay(session, delivery_id, error)
        record_delivery_failure(
            session, delivery_id, lease_token, error, now=now, retry_in=retry_in
        )
        if retry_in is None:
            return {"status": "failed"}
        raise task.retry(exc=error, countdown=retry_in.total_seconds()) from error
    record_delivery_success(
        session,
        delivery_id,
        lease_token,
        result.provider_message_id,
        now=utc_now(),
    )
    return {"status": "delivered"}


@celery_app.task(
    bind=True,
    name="app.tasks.delivery.deliver_external",
    max_retries=_MAX_ATTEMPTS - 1,
    soft_time_limit=20,
    time_limit=25,
    ignore_result=True,
)
def deliver_external(task: Task, delivery_id_value: str, lease_token_value: str) -> dict[str, str]:
    delivery_id = UUID(delivery_id_value)
    lease_token = UUID(lease_token_value)
    session = get_db_session()
    now = utc_now()
    try:
        message = prepare_claimed_external_delivery(
            session,
            delivery_id,
            lease_token,
            credential_cipher_from_config(current_app.config),
            cast(str, current_app.config["SECRET_KEY"]),
            now=now,
        )
        if message is None:
            return {"status": "stale"}
        if isinstance(message, EmailMessage):
            result = get_email_client(current_app).send(message)
        else:
            result = get_webhook_client(current_app).send(message)
    except (CredentialEncryptionError, DestinationError, SoftTimeLimitExceeded) as error:
        if isinstance(error, CredentialEncryptionError):
            failure = PermanentDestinationError(
                "Stored destination configuration could not be read.",
                code="credential_decryption_failed",
            )
        elif isinstance(error, SoftTimeLimitExceeded):
            failure = TransientDestinationError("Delivery timed out.", code="delivery_timeout")
        else:
            failure = error
        retry_in = _retry_delay(session, delivery_id, failure)
        record_delivery_failure(
            session, delivery_id, lease_token, failure, now=utc_now(), retry_in=retry_in
        )
        if retry_in is None:
            return {"status": "failed"}
        raise task.retry(exc=failure, countdown=retry_in.total_seconds()) from None
    record_delivery_success(
        session, delivery_id, lease_token, result.provider_message_id, now=utc_now()
    )
    return {"status": "delivered"}


def _retry_delay(session: Session, delivery_id: UUID, error: DestinationError) -> timedelta | None:
    delivery = session.get(Delivery, delivery_id)
    attempts = delivery.attempt_count if delivery is not None else _MAX_ATTEMPTS
    if not isinstance(error, TransientDestinationError) or attempts >= _MAX_ATTEMPTS:
        return None
    if isinstance(error, DestinationRateLimitedError) and error.retry_after_seconds is not None:
        return timedelta(seconds=error.retry_after_seconds)
    maximum_seconds = min(30 * (2 ** max(attempts - 1, 0)), 10 * 60)
    return timedelta(seconds=SystemRandom().randint(1, maximum_seconds))
