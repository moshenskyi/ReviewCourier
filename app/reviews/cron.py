import logging
from collections.abc import Generator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import timedelta
from typing import Any, cast

from flask import Flask
from sqlalchemy import Connection, text
from sqlalchemy.orm import Session

from app.apps.repository import AppRepository
from app.clock import utc_now
from app.extensions import db, get_db_session
from app.providers.errors import (
    ConnectionNeedsAttentionError,
    PermanentProviderError,
    ProviderRateLimitedError,
    TransientProviderError,
)
from app.providers.google_play.client import get_reviews_client, get_token_client
from app.providers.service import credential_cipher_from_config
from app.reviews.models import PollingExecution
from app.reviews.polling import (
    poll_google_play_app,
    record_attention_required,
    record_transient_poll_failure,
)
from app.security.credentials import CredentialEncryptionError

logger = logging.getLogger(__name__)

_ADVISORY_LOCK_KEY = 5_248_675_643_766_812_773
_APP_LEASE_DURATION = timedelta(minutes=15)
_CLAIM_BATCH_SIZE = 100


@dataclass(frozen=True, slots=True)
class CronPollResult:
    status: str
    apps_processed: int = 0
    reviews_discovered: int = 0
    failures: int = 0


def run_cron_poll(app: Flask) -> CronPollResult:
    """Poll every currently-due app synchronously and return after dispatching deliveries."""
    with _polling_lock() as acquired:
        if not acquired:
            logger.warning("cron_poll_skipped reason=overlapping_run")
            return CronPollResult(status="skipped")

        session = get_db_session()
        execution = PollingExecution()
        execution.status = "running"
        execution.started_at = utc_now()
        execution.apps_processed = 0
        execution.reviews_discovered = 0
        execution.failures = 0
        session.add(execution)
        session.commit()
        execution_id = execution.id
        logger.info("cron_poll_started execution_id=%s", execution_id)

        try:
            result = _process_due_apps(app, session)
            completed = session.get(PollingExecution, execution_id)
            assert completed is not None
            completed.status = "completed"
            completed.finished_at = utc_now()
            completed.apps_processed = result.apps_processed
            completed.reviews_discovered = result.reviews_discovered
            completed.failures = result.failures
            session.commit()
            _dispatch_due_deliveries()
            logger.info(
                "cron_poll_completed execution_id=%s apps_processed=%d "
                "reviews_discovered=%d failures=%d",
                execution_id,
                result.apps_processed,
                result.reviews_discovered,
                result.failures,
            )
            return result
        except Exception:
            session.rollback()
            failed = session.get(PollingExecution, execution_id)
            if failed is not None:
                failed.status = "failed"
                failed.finished_at = utc_now()
                failed.error_message = "The polling job failed unexpectedly."
                session.commit()
            logger.exception("cron_poll_failed execution_id=%s", execution_id)
            raise


def _process_due_apps(app: Flask, session: Session) -> CronPollResult:
    apps_processed = 0
    reviews_discovered = 0
    failures = 0
    claim_time = utc_now()
    repository = AppRepository(session)

    while claims := repository.claim_due(
        claim_time,
        limit=_CLAIM_BATCH_SIZE,
        lease_duration=_APP_LEASE_DURATION,
    ):
        for claim in claims:
            apps_processed += 1
            now = utc_now()
            try:
                result = poll_google_play_app(
                    session,
                    claim.app_id,
                    claim.lease_token,
                    credential_cipher_from_config(app.config),
                    get_reviews_client(app),
                    get_token_client(app),
                    now=now,
                )
                reviews_discovered += result.created + result.updated
            except (ProviderRateLimitedError, TransientProviderError) as error:
                failures += 1
                record_transient_poll_failure(
                    session,
                    claim.app_id,
                    claim.lease_token,
                    error,
                    now=now,
                    retry_in=None,
                )
                logger.warning("cron_app_poll_failed app_id=%s code=%s", claim.app_id, error.code)
            except (ConnectionNeedsAttentionError, PermanentProviderError) as error:
                failures += 1
                record_attention_required(session, claim.app_id, claim.lease_token, error, now=now)
                logger.warning("cron_app_poll_failed app_id=%s code=%s", claim.app_id, error.code)
            except CredentialEncryptionError:
                failures += 1
                error = PermanentProviderError(
                    "Stored Google credentials could not be read.",
                    code="credential_decryption_failed",
                )
                record_attention_required(session, claim.app_id, claim.lease_token, error, now=now)
                logger.warning("cron_app_poll_failed app_id=%s code=%s", claim.app_id, error.code)
            except Exception:
                failures += 1
                error = TransientProviderError(
                    "Unexpected provider polling failure.", code="unexpected_poll_failure"
                )
                record_transient_poll_failure(
                    session,
                    claim.app_id,
                    claim.lease_token,
                    error,
                    now=now,
                    retry_in=None,
                )
                logger.exception("cron_app_poll_failed app_id=%s code=%s", claim.app_id, error.code)

    return CronPollResult(
        status="completed",
        apps_processed=apps_processed,
        reviews_discovered=reviews_discovered,
        failures=failures,
    )


def _dispatch_due_deliveries() -> None:
    from app.tasks.delivery import schedule_due_deliveries

    try:
        cast(Any, schedule_due_deliveries).apply_async()
    except Exception:
        logger.exception("cron_delivery_dispatch_failed")


@contextmanager
def _polling_lock() -> Generator[bool]:
    """Hold one PostgreSQL session-level advisory lock for the complete cron run."""
    connection = db.engine.connect()
    acquired = _try_lock(connection)
    try:
        yield acquired
    finally:
        if acquired and connection.dialect.name == "postgresql":
            connection.execute(
                text("SELECT pg_advisory_unlock(:lock_key)"), {"lock_key": _ADVISORY_LOCK_KEY}
            )
        connection.close()


def _try_lock(connection: Connection) -> bool:
    if connection.dialect.name != "postgresql":
        return True
    return bool(
        connection.execute(
            text("SELECT pg_try_advisory_lock(:lock_key)"),
            {"lock_key": _ADVISORY_LOCK_KEY},
        ).scalar_one()
    )
