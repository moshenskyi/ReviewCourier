# pyright: reportUnknownMemberType=false, reportUntypedFunctionDecorator=false

from datetime import timedelta
from random import SystemRandom
from typing import Any, cast
from uuid import UUID

from celery import Task
from flask import current_app

from app.apps.repository import AppRepository
from app.clock import utc_now
from app.extensions import get_db_session
from app.providers.errors import (
    ConnectionNeedsAttentionError,
    PermanentProviderError,
    ProviderRateLimitedError,
    TransientProviderError,
)
from app.providers.google_play.client import get_reviews_client, get_token_client
from app.providers.service import credential_cipher_from_config
from app.reviews.polling import (
    poll_google_play_app,
    record_attention_required,
    record_transient_poll_failure,
)
from app.security.credentials import CredentialEncryptionError
from app.tasks.celery_app import celery_app

_LEASE_DURATION = timedelta(minutes=15)
_SCHEDULER_BATCH_SIZE = 100
_MAX_RETRIES = 4


@celery_app.task(name="app.tasks.polling.schedule_due_apps", ignore_result=True)
def schedule_due_apps() -> int:
    repository = AppRepository(get_db_session())
    claims = repository.claim_due(
        utc_now(), limit=_SCHEDULER_BATCH_SIZE, lease_duration=_LEASE_DURATION
    )
    dispatched = 0
    for claim in claims:
        try:
            cast(Any, poll_google_play).apply_async(
                args=(str(claim.app_id), str(claim.lease_token))
            )
        except Exception:
            # A broker outage must not strand the durable claim until lease expiry.
            repository.release_claim(claim.app_id, claim.lease_token)
        else:
            dispatched += 1
    return dispatched


@celery_app.task(
    bind=True,
    name="app.tasks.polling.poll_google_play",
    max_retries=_MAX_RETRIES,
    ignore_result=True,
)
def poll_google_play(task: Task, app_id_value: str, lease_token_value: str) -> dict[str, int | str]:
    app_id = UUID(app_id_value)
    lease_token = UUID(lease_token_value)
    session = get_db_session()
    now = utc_now()
    try:
        result = poll_google_play_app(
            session,
            app_id,
            lease_token,
            credential_cipher_from_config(current_app.config),
            get_reviews_client(current_app),
            get_token_client(current_app),
            now=now,
        )
    except (ProviderRateLimitedError, TransientProviderError) as error:
        retries = cast(int, task.request.retries)
        exhausted = retries >= _MAX_RETRIES
        retry_in = None if exhausted else _retry_delay(retries)
        record_transient_poll_failure(
            session,
            app_id,
            lease_token,
            error,
            now=now,
            retry_in=retry_in,
        )
        if exhausted:
            return {"status": "retry_exhausted"}
        assert retry_in is not None
        raise task.retry(exc=error, countdown=retry_in.total_seconds()) from error
    except (ConnectionNeedsAttentionError, PermanentProviderError) as error:
        record_attention_required(session, app_id, lease_token, error, now=now)
        return {"status": "needs_attention"}
    except CredentialEncryptionError:
        error = PermanentProviderError(
            "Stored Google credentials could not be read.", code="credential_decryption_failed"
        )
        record_attention_required(session, app_id, lease_token, error, now=now)
        return {"status": "needs_attention"}
    return {
        "status": result.status,
        "fetched": result.fetched,
        "created": result.created,
        "updated": result.updated,
        "unchanged": result.unchanged,
    }


def _retry_delay(retries: int) -> timedelta:
    maximum_seconds = min(30 * (2**retries), 10 * 60)
    return timedelta(seconds=SystemRandom().randint(1, maximum_seconds))
