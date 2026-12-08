import hashlib
import hmac
import json
import secrets
from collections.abc import Mapping
from contextlib import suppress
from datetime import UTC, datetime, timedelta
from typing import cast
from uuid import UUID, uuid4

from pydantic import ValidationError
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.apps.models import MobileApp
from app.auth.service import InvalidRegistrationError, normalize_email
from app.clock import utc_now
from app.destinations.domain import (
    ConnectCodeIssue,
    DeliveryStatus,
    DestinationStatus,
    DestinationType,
    EmailMessage,
    SlackMessage,
    TelegramConnectResult,
    TelegramMessage,
    WebhookMessage,
)
from app.destinations.errors import DestinationError, PermanentDestinationError
from app.destinations.models import (
    AppDestinationRule,
    Delivery,
    Destination,
    DestinationEmailChallenge,
    TelegramConnectCode,
)
from app.destinations.repository import DeliveryRepository, DestinationRepository
from app.destinations.schemas import (
    EmailDestinationConfig,
    SlackDestinationConfig,
    SlackOAuthResponse,
    TelegramChat,
    TelegramDestinationConfig,
    TelegramUpdate,
    WebhookDestinationConfig,
)
from app.destinations.templates import build_review_email, build_slack_message
from app.destinations.webhook import validate_webhook_url
from app.rendering.domain import CardFallbackReason, ReviewCardData
from app.reviews.models import NotificationEvent
from app.security.credentials import CredentialCipher, CredentialEncryptionError
from app.workspaces.models import Workspace

_CONNECT_CODE_LIFETIME = timedelta(minutes=15)
_MAX_TELEGRAM_TEXT = 4096


def issue_telegram_connect_code(
    session: Session,
    workspace_id: UUID,
    signing_secret: str,
    *,
    now: datetime | None = None,
) -> ConnectCodeIssue:
    issued_at = now or utc_now()
    code = secrets.token_urlsafe(18)
    repository = DestinationRepository(session)
    existing = repository.get_connect_code_for_workspace(workspace_id)
    if existing is not None:
        repository.delete(existing)
        repository.flush()
    challenge = TelegramConnectCode()
    challenge.id = uuid4()
    challenge.workspace_id = workspace_id
    challenge.code_hash = _connect_code_hash(signing_secret, code)
    challenge.expires_at = issued_at + _CONNECT_CODE_LIFETIME
    challenge.created_at = issued_at
    repository.add(challenge)
    repository.commit()
    return ConnectCodeIssue(code=code, expires_at=challenge.expires_at)


def connect_telegram_from_update(
    session: Session,
    update: TelegramUpdate,
    signing_secret: str,
    cipher: CredentialCipher,
    *,
    now: datetime | None = None,
) -> TelegramConnectResult:
    repository = DestinationRepository(session)
    if repository.update_seen(update.update_id):
        session.rollback()
        return TelegramConnectResult.DUPLICATE

    message = update.incoming_message
    is_connect_command, code = _connect_command_from_text(
        message.text if message is not None else None
    )
    if message is None or not is_connect_command:
        repository.commit()
        return TelegramConnectResult.IGNORED
    if code is None:
        repository.commit()
        return TelegramConnectResult.INVALID_CODE

    challenge = repository.get_connect_code_by_hash(
        _connect_code_hash(signing_secret, code), for_update=True
    )
    if challenge is None or _as_utc(challenge.expires_at) <= _as_utc(now or utc_now()):
        if challenge is not None:
            repository.delete(challenge)
        repository.commit()
        return TelegramConnectResult.INVALID_CODE

    destination = repository.get_telegram_for_workspace(challenge.workspace_id)
    if destination is None:
        destination = Destination()
        destination.id = uuid4()
        destination.workspace_id = challenge.workspace_id
        destination.type = DestinationType.TELEGRAM.value
        destination.created_at = now or utc_now()
        repository.add(destination)
    destination.label = _chat_label(message.chat)
    destination.status = DestinationStatus.CONNECTED.value
    destination.last_error_at = None
    destination.last_error_code = None
    destination.last_error_message = None
    _store_telegram_config(
        destination,
        TelegramDestinationConfig(chat_id=str(message.chat.id), chat_type=message.chat.type),
        cipher,
    )
    repository.flush()
    _enable_default_rules(session, repository, destination)
    repository.delete(challenge)
    _create_delivery(repository, destination.id, now=now or utc_now())
    repository.commit()
    return TelegramConnectResult.CONNECTED


def disconnect_telegram(session: Session, workspace_id: UUID) -> bool:
    return disconnect_destination(session, workspace_id, DestinationType.TELEGRAM)


def disconnect_destination(
    session: Session, workspace_id: UUID, destination_type: DestinationType
) -> bool:
    repository = DestinationRepository(session)
    destination = repository.get_for_workspace(
        workspace_id, destination_type.value, for_update=True
    )
    if destination is None or destination.status == DestinationStatus.DISCONNECTED.value:
        return False
    destination.encrypted_config = None
    destination.config_nonce = None
    destination.encryption_key_version = None
    destination.status = DestinationStatus.DISCONNECTED.value
    destination.last_error_code = None
    destination.last_error_message = None
    for rule in destination.app_rules:
        rule.enabled = False
    challenge = session.scalar(
        select(DestinationEmailChallenge).where(
            DestinationEmailChallenge.destination_id == destination.id
        )
    )
    if challenge is not None:
        session.delete(challenge)
    _cancel_pending_deliveries(session, destination.id)
    repository.commit()
    return True


def _cancel_pending_deliveries(session: Session, destination_id: UUID) -> None:
    session.execute(
        update(Delivery)
        .where(
            Delivery.destination_id == destination_id,
            Delivery.status.in_(
                (
                    DeliveryStatus.QUEUED.value,
                    DeliveryStatus.SENDING.value,
                    DeliveryStatus.RETRYING.value,
                )
            ),
        )
        .values(
            status=DeliveryStatus.FAILED.value,
            lease_token=None,
            lease_expires_at=None,
            error_code="destination_disconnected",
            error_message="The destination changed before this message was delivered.",
        ),
        execution_options={"synchronize_session": False},
    )


def queue_test_delivery(
    session: Session,
    workspace_id: UUID,
    destination_type: DestinationType = DestinationType.TELEGRAM,
    *,
    now: datetime | None = None,
) -> Delivery:
    repository = DestinationRepository(session)
    destination = repository.get_for_workspace(workspace_id, destination_type.value)
    if (
        destination is None
        or destination.status
        in (DestinationStatus.DISCONNECTED.value, DestinationStatus.PENDING_VERIFICATION.value)
        or destination.encrypted_config is None
    ):
        raise DestinationError(f"Connect {destination_type.value.title()} before sending a test.")
    if destination.status == DestinationStatus.NEEDS_ATTENTION.value:
        destination.status = DestinationStatus.RETRYING.value
    delivery = _create_delivery(repository, destination.id, now=now or utc_now())
    repository.commit()
    return delivery


def connect_slack(
    session: Session,
    workspace_id: UUID,
    provider_response: Mapping[str, object],
    cipher: CredentialCipher,
    *,
    now: datetime | None = None,
) -> Destination:
    try:
        grant = SlackOAuthResponse.model_validate(provider_response)
    except ValidationError as error:
        raise DestinationError("Slack returned an invalid authorization response.") from error
    scopes = {scope for value in grant.scope.split(",") for scope in value.split()}
    if not grant.ok or "incoming-webhook" not in scopes:
        raise DestinationError("Slack did not grant incoming webhook access.")
    team_name = grant.team.get("name")
    if not isinstance(team_name, str) or not team_name.strip():
        raise DestinationError("Slack did not identify the connected workspace.")

    repository = DestinationRepository(session)
    destination = repository.get_for_workspace(workspace_id, DestinationType.SLACK.value)
    connected_at = now or utc_now()
    if destination is None:
        destination = Destination()
        destination.id = uuid4()
        destination.workspace_id = workspace_id
        destination.type = DestinationType.SLACK.value
        destination.created_at = connected_at
        repository.add(destination)
    destination.label = f"{team_name.strip()} · {grant.incoming_webhook.channel}"[:255]
    destination.status = DestinationStatus.CONNECTED.value
    destination.last_error_at = None
    destination.last_error_code = None
    destination.last_error_message = None
    _store_destination_config(
        destination,
        SlackDestinationConfig(
            webhook_url=grant.incoming_webhook.url,
            channel_id=grant.incoming_webhook.channel_id,
        ).model_dump(mode="json"),
        cipher,
    )
    repository.flush()
    _enable_default_rules(session, repository, destination)
    repository.commit()
    return destination


def connect_email(
    session: Session,
    workspace_id: UUID,
    email_value: str,
    cipher: CredentialCipher,
    signing_secret: str,
    *,
    now: datetime | None = None,
) -> ConnectCodeIssue:
    try:
        email = normalize_email(email_value)
    except InvalidRegistrationError:
        raise DestinationError("Enter a valid destination email address.") from None
    if len(email) > 255:
        raise DestinationError("Destination email addresses must be at most 255 characters.")
    issued_at = now or utc_now()
    destination = _replace_destination(session, workspace_id, DestinationType.EMAIL, now=issued_at)
    destination.label = email
    destination.status = DestinationStatus.PENDING_VERIFICATION.value
    _store_destination_config(destination, EmailDestinationConfig(email=email).model_dump(), cipher)
    previous = session.scalar(
        select(DestinationEmailChallenge).where(
            DestinationEmailChallenge.destination_id == destination.id
        )
    )
    if previous is not None:
        session.delete(previous)
        session.flush()
    challenge = DestinationEmailChallenge()
    challenge.id = uuid4()
    challenge.destination_id = destination.id
    challenge.expires_at = issued_at + timedelta(minutes=30)
    challenge.attempt_count = 0
    code = destination_email_code(signing_secret, challenge.id)
    challenge.code_hash = _connect_code_hash(signing_secret, f"{challenge.id}:{code}")
    session.add(challenge)
    repository = DestinationRepository(session)
    delivery = _create_delivery(repository, destination.id, now=issued_at)
    delivery.email_verification_id = challenge.id
    session.commit()
    return ConnectCodeIssue(code=code, expires_at=challenge.expires_at)


def destination_email_code(signing_secret: str, challenge_id: UUID) -> str:
    # Re-derive the same code in the worker so broker messages contain only identifiers.
    digest = _connect_code_hash(signing_secret, f"destination-email:{challenge_id}")
    return f"{int(digest, 16) % 100_000_000:08d}"


def verify_destination_email(
    session: Session,
    workspace_id: UUID,
    code: str,
    signing_secret: str,
    *,
    now: datetime | None = None,
) -> None:
    repository = DestinationRepository(session)
    destination = repository.get_for_workspace(workspace_id, "email", for_update=True)
    challenge = (
        session.scalar(
            select(DestinationEmailChallenge)
            .where(DestinationEmailChallenge.destination_id == destination.id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        if destination is not None
        else None
    )
    if (
        destination is None
        or destination.status != DestinationStatus.PENDING_VERIFICATION.value
        or challenge is None
        or challenge.attempt_count >= 10
        or _as_utc(challenge.expires_at) <= _as_utc(now or utc_now())
    ):
        session.rollback()
        raise DestinationError("The verification code is invalid or expired.")
    expected = _connect_code_hash(signing_secret, f"{challenge.id}:{code.strip()}")
    if not hmac.compare_digest(expected, challenge.code_hash):
        challenge.attempt_count += 1
        session.commit()
        raise DestinationError("The verification code is invalid or expired.")
    session.execute(
        update(Delivery)
        .where(
            Delivery.destination_id == destination.id,
            Delivery.email_verification_id == challenge.id,
            Delivery.status.in_(("queued", "sending", "retrying")),
        )
        .values(
            status=DeliveryStatus.FILTERED.value,
            lease_token=None,
            lease_expires_at=None,
            error_code=None,
            error_message=None,
        ),
        execution_options={"synchronize_session": False},
    )
    destination.status = DestinationStatus.CONNECTED.value
    destination.last_error_at = None
    destination.last_error_code = None
    destination.last_error_message = None
    session.delete(challenge)
    _enable_default_rules(session, repository, destination)
    session.commit()


def connect_webhook(
    session: Session,
    workspace_id: UUID,
    url: str,
    cipher: CredentialCipher,
    *,
    now: datetime | None = None,
) -> str:
    parsed = validate_webhook_url(url)
    signing_secret = secrets.token_urlsafe(32)
    destination = _replace_destination(
        session, workspace_id, DestinationType.WEBHOOK, now=now or utc_now()
    )
    destination.label = parsed.hostname or "Webhook"
    destination.status = DestinationStatus.CONNECTED.value
    _store_destination_config(
        destination,
        WebhookDestinationConfig(url=url, signing_secret=signing_secret).model_dump(),
        cipher,
    )
    _enable_default_rules(session, DestinationRepository(session), destination)
    session.commit()
    return signing_secret


def _replace_destination(
    session: Session, workspace_id: UUID, destination_type: DestinationType, *, now: datetime
) -> Destination:
    # Serialize first-connect and replacement for these workspace-owned destinations.
    if (
        session.scalar(select(Workspace.id).where(Workspace.id == workspace_id).with_for_update())
        is None
    ):
        raise DestinationError("The workspace is unavailable.")
    repository = DestinationRepository(session)
    destination = repository.get_for_workspace(
        workspace_id, destination_type.value, for_update=True
    )
    if destination is None:
        destination = Destination()
        destination.id = uuid4()
        destination.workspace_id = workspace_id
        destination.type = destination_type.value
        destination.created_at = now
        destination.label = destination_type.value.title()
        session.add(destination)
        session.flush()
    _cancel_pending_deliveries(session, destination.id)
    for rule in destination.app_rules:
        rule.enabled = False
    destination.last_error_at = None
    destination.last_error_code = None
    destination.last_error_message = None
    return destination


def create_deliveries_for_events(
    session: Session, event_ids: tuple[UUID, ...], *, now: datetime
) -> int:
    if not event_ids:
        return 0
    events = list(
        session.scalars(select(NotificationEvent).where(NotificationEvent.id.in_(event_ids)))
    )
    events_by_app: dict[UUID, list[NotificationEvent]] = {}
    for event in events:
        events_by_app.setdefault(event.app_id, []).append(event)
    repository = DestinationRepository(session)
    delivery_repository = DeliveryRepository(session)
    created = 0
    for rule in repository.list_rules_for_apps(tuple(events_by_app)):
        if rule.destination.status in (
            DestinationStatus.DISCONNECTED.value,
            DestinationStatus.PENDING_VERIFICATION.value,
        ):
            continue
        for event in events_by_app.get(rule.app_id, []):
            if delivery_repository.get_existing(event.id, rule.destination_id) is not None:
                continue
            delivery = Delivery()
            delivery.id = uuid4()
            delivery.event_id = event.id
            delivery.destination_id = rule.destination_id
            delivery.status = (
                DeliveryStatus.QUEUED.value
                if _rule_matches(rule, event)
                else DeliveryStatus.FILTERED.value
            )
            delivery.available_at = now
            delivery.created_at = now
            delivery.updated_at = now
            delivery_repository.add(delivery)
            created += 1
    return created


def enable_default_rules_for_app(session: Session, mobile_app: MobileApp) -> None:
    """Attach a newly verified app to existing connected destinations."""
    repository = DestinationRepository(session)
    for destination in repository.list_for_workspace(mobile_app.workspace_id):
        if destination.status in (
            DestinationStatus.DISCONNECTED.value,
            DestinationStatus.PENDING_VERIFICATION.value,
        ):
            continue
        rule = repository.get_rule(mobile_app.id, destination.id)
        if rule is None:
            rule = AppDestinationRule()
            rule.id = uuid4()
            rule.app_id = mobile_app.id
            rule.destination_id = destination.id
            repository.add(rule)
        rule.enabled = True
        rule.min_rating = 1
        rule.max_rating = 5
        rule.notify_edits = True
        rule.delivery_mode = "individual"


def prepare_claimed_delivery(
    session: Session,
    delivery_id: UUID,
    lease_token: UUID,
    cipher: CredentialCipher,
    *,
    now: datetime,
) -> TelegramMessage | None:
    delivery = _get_delivery_for_attempt(session, delivery_id, lease_token, now)
    if delivery is None:
        return None
    destination = delivery.destination
    config = decrypt_telegram_config(destination, cipher)
    text = _test_message() if delivery.event is None else _review_message(delivery.event)
    fallback_reason = (
        CardFallbackReason(delivery.fallback_reason) if delivery.fallback_reason else None
    )
    review_card = None
    if fallback_reason is None:
        try:
            review_card = (
                build_test_review_card()
                if delivery.event is None
                else build_review_card(delivery.event)
            )
        except ValueError:
            fallback_reason = CardFallbackReason.CONTENT_TOO_LARGE
    delivery.status = DeliveryStatus.SENDING.value
    delivery.attempt_count += 1
    delivery.last_attempt_at = now
    session.commit()
    return TelegramMessage(
        chat_id=config.chat_id,
        text=text,
        review_card=review_card,
        fallback_reason=fallback_reason,
    )


def _get_delivery_for_attempt(
    session: Session, delivery_id: UUID, lease_token: UUID, now: datetime
) -> Delivery | None:
    delivery = DeliveryRepository(session).get_claimed(delivery_id, lease_token, for_update=True)
    if (
        delivery is None
        or delivery.status not in ("queued", "retrying")
        or _as_utc(delivery.available_at) > _as_utc(now)
        or delivery.lease_expires_at is None
        or _as_utc(delivery.lease_expires_at) <= _as_utc(now)
        or delivery.destination.status not in ("connected", "retrying", "pending_verification")
    ):
        session.rollback()
        return None
    if delivery.attempt_count >= 4:
        raise PermanentDestinationError(
            "Delivery attempt limit reached.", code="delivery_attempt_limit"
        )
    return delivery


def record_telegram_presentation(
    session: Session,
    delivery_id: UUID,
    lease_token: UUID,
    fallback_reason: CardFallbackReason | None,
) -> bool:
    delivery = DeliveryRepository(session).get_claimed(delivery_id, lease_token, for_update=True)
    if delivery is None or delivery.status != DeliveryStatus.SENDING.value:
        session.rollback()
        return False
    delivery.presentation = "text_fallback" if fallback_reason else "card"
    delivery.fallback_reason = fallback_reason.value if fallback_reason else None
    session.commit()
    return True


def prepare_claimed_slack_delivery(
    session: Session,
    delivery_id: UUID,
    lease_token: UUID,
    cipher: CredentialCipher,
    *,
    now: datetime,
) -> SlackMessage | None:
    delivery = _get_delivery_for_attempt(session, delivery_id, lease_token, now)
    if delivery is None:
        return None
    config = decrypt_slack_config(delivery.destination, cipher)
    message = build_slack_message(config.webhook_url, delivery.event)
    delivery.status = DeliveryStatus.SENDING.value
    delivery.attempt_count += 1
    delivery.last_attempt_at = now
    session.commit()
    return message


def prepare_claimed_external_delivery(
    session: Session,
    delivery_id: UUID,
    lease_token: UUID,
    cipher: CredentialCipher,
    signing_secret: str,
    *,
    now: datetime,
) -> EmailMessage | WebhookMessage | None:
    delivery = _get_delivery_for_attempt(session, delivery_id, lease_token, now)
    if delivery is None:
        return None
    destination = delivery.destination
    value = _decrypt_destination_config(destination, cipher, destination.type.title())
    try:
        if destination.type == DestinationType.EMAIL.value:
            email_config = EmailDestinationConfig.model_validate(value)
            if delivery.email_verification_id is not None:
                challenge = session.get(DestinationEmailChallenge, delivery.email_verification_id)
                if (
                    challenge is None
                    or challenge.destination_id != destination.id
                    or destination.status != DestinationStatus.PENDING_VERIFICATION.value
                    or _as_utc(challenge.expires_at) <= _as_utc(now)
                    or challenge.attempt_count >= 10
                ):
                    raise PermanentDestinationError(
                        "Email verification has expired. Request a new code.",
                        code="email_verification_expired",
                    )
                code = destination_email_code(signing_secret, challenge.id)
                subject = "Verify your ReviewCourier destination"
                text = (
                    "A ReviewCourier user requested app review notifications at this address.\n\n"
                    f"Your verification code is {code}.\n\n"
                    "Enter it on the Destinations screen in your ReviewCourier dashboard. "
                    "The code expires 30 minutes after it was requested."
                )
                message = EmailMessage(
                    email=email_config.email,
                    subject=subject,
                    text=text,
                    idempotency_key=f"delivery-{delivery.id}",
                )
            elif destination.status == DestinationStatus.PENDING_VERIFICATION.value:
                raise PermanentDestinationError("Verify the destination email before delivery.")
            else:
                message = build_review_email(
                    email_config.email, f"delivery-{delivery.id}", delivery.event
                )
        elif destination.type == DestinationType.WEBHOOK.value:
            webhook_config = WebhookDestinationConfig.model_validate(value)
            event = delivery.event
            payload = {
                "event": event.event_type if event is not None else "test.notification",
                "id": str(event.id if event is not None else delivery.id),
                "created_at": _as_utc(
                    event.created_at if event is not None else delivery.created_at
                ).isoformat(),
                "data": {
                    "app": {
                        "id": str(event.app.id),
                        "package_name": event.app.package_name,
                        "display_name": event.app.display_name,
                    }
                    if event is not None
                    else {"display_name": "Example App"},
                    "review": event.payload
                    if event is not None
                    else {
                        "rating": 5,
                        "body": "Test notification from ReviewCourier.",
                    },
                },
            }
            body = json.dumps(
                payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")
            ).encode()
            if len(body) > 128 * 1024:
                raise PermanentDestinationError(
                    "Webhook payload is too large.", code="webhook_payload_too_large"
                )
            message = WebhookMessage(
                url=webhook_config.url,
                signing_secret=webhook_config.signing_secret,
                body=body,
                delivery_id=delivery.id,
            )
        else:
            raise PermanentDestinationError("Unsupported destination type.")
    except ValidationError:
        raise CredentialEncryptionError("Stored destination configuration is invalid.") from None
    delivery.status = DeliveryStatus.SENDING.value
    delivery.attempt_count += 1
    delivery.last_attempt_at = now
    session.commit()
    return message


def record_delivery_success(
    session: Session,
    delivery_id: UUID,
    lease_token: UUID,
    provider_message_id: str,
    *,
    now: datetime,
) -> bool:
    delivery = DeliveryRepository(session).get_claimed(delivery_id, lease_token)
    if delivery is None:
        session.rollback()
        return False
    delivery.status = DeliveryStatus.DELIVERED.value
    delivery.provider_message_id = provider_message_id[:255]
    delivery.error_code = None
    delivery.error_message = None
    delivery.lease_token = None
    delivery.lease_expires_at = None
    destination = delivery.destination
    if delivery.email_verification_id is None:
        destination.status = DestinationStatus.CONNECTED.value
    destination.last_success_at = now
    destination.last_error_at = None
    destination.last_error_code = None
    destination.last_error_message = None
    session.commit()
    return True


def record_delivery_failure(
    session: Session,
    delivery_id: UUID,
    lease_token: UUID,
    error: DestinationError,
    *,
    now: datetime,
    retry_in: timedelta | None,
) -> bool:
    session.rollback()
    delivery = DeliveryRepository(session).get_claimed(delivery_id, lease_token)
    if delivery is None:
        session.rollback()
        return False
    delivery.error_code = error.code[:64]
    destination = delivery.destination
    provider_name = destination.type.title()
    delivery.error_message = (
        f"{provider_name} delivery failed. Reconnect the destination if the problem continues."
    )
    destination.last_error_at = now
    destination.last_error_code = delivery.error_code
    destination.last_error_message = delivery.error_message
    if retry_in is None:
        delivery.status = DeliveryStatus.FAILED.value
        delivery.lease_token = None
        delivery.lease_expires_at = None
        if delivery.email_verification_id is None:
            destination.status = DestinationStatus.NEEDS_ATTENTION.value
    else:
        delivery.status = DeliveryStatus.RETRYING.value
        delivery.available_at = now + retry_in
        delivery.lease_expires_at = delivery.available_at + timedelta(minutes=5)
        if delivery.email_verification_id is None:
            destination.status = DestinationStatus.RETRYING.value
    session.commit()
    return True


def decrypt_telegram_config(
    destination: Destination, cipher: CredentialCipher
) -> TelegramDestinationConfig:
    if (
        destination.encrypted_config is None
        or destination.config_nonce is None
        or destination.encryption_key_version is None
    ):
        raise CredentialEncryptionError("Telegram destination configuration is unavailable.")
    value = cipher.decrypt(
        destination.encrypted_config,
        destination.config_nonce,
        destination.encryption_key_version,
        _destination_aad(destination),
    )
    try:
        return TelegramDestinationConfig.model_validate(value)
    except ValidationError as error:
        raise CredentialEncryptionError(
            "Stored Telegram destination configuration is invalid."
        ) from error


def decrypt_slack_config(
    destination: Destination, cipher: CredentialCipher
) -> SlackDestinationConfig:
    value = _decrypt_destination_config(destination, cipher, "Slack")
    try:
        return SlackDestinationConfig.model_validate(value)
    except ValidationError as error:
        raise CredentialEncryptionError(
            "Stored Slack destination configuration is invalid."
        ) from error


def _store_telegram_config(
    destination: Destination, config: TelegramDestinationConfig, cipher: CredentialCipher
) -> None:
    _store_destination_config(destination, config.model_dump(mode="json"), cipher)


def _store_destination_config(
    destination: Destination, config: Mapping[str, object], cipher: CredentialCipher
) -> None:
    ciphertext, nonce, key_version = cipher.encrypt(config, _destination_aad(destination))
    destination.encrypted_config = ciphertext
    destination.config_nonce = nonce
    destination.encryption_key_version = key_version


def _decrypt_destination_config(
    destination: Destination, cipher: CredentialCipher, provider_name: str
) -> dict[str, object]:
    if (
        destination.encrypted_config is None
        or destination.config_nonce is None
        or destination.encryption_key_version is None
    ):
        raise CredentialEncryptionError(
            f"{provider_name} destination configuration is unavailable."
        )
    return cast(
        dict[str, object],
        cipher.decrypt(
            destination.encrypted_config,
            destination.config_nonce,
            destination.encryption_key_version,
            _destination_aad(destination),
        ),
    )


def _destination_aad(destination: Destination) -> bytes:
    return f"destination:{destination.id}:{destination.workspace_id}:{destination.type}".encode()


def _enable_default_rules(
    session: Session, repository: DestinationRepository, destination: Destination
) -> None:
    apps = list(
        session.scalars(select(MobileApp).where(MobileApp.workspace_id == destination.workspace_id))
    )
    for mobile_app in apps:
        rule = repository.get_rule(mobile_app.id, destination.id)
        if rule is None:
            rule = AppDestinationRule()
            rule.id = uuid4()
            rule.app_id = mobile_app.id
            rule.destination_id = destination.id
            repository.add(rule)
        rule.enabled = True
        rule.min_rating = 1
        rule.max_rating = 5
        rule.notify_edits = True
        rule.delivery_mode = "individual"


def _create_delivery(
    repository: DestinationRepository, destination_id: UUID, *, now: datetime
) -> Delivery:
    delivery = Delivery()
    delivery.id = uuid4()
    delivery.destination_id = destination_id
    delivery.event_id = None
    delivery.status = DeliveryStatus.QUEUED.value
    delivery.available_at = now
    delivery.created_at = now
    delivery.updated_at = now
    repository.add(delivery)
    return delivery


def _connect_code_hash(secret: str, code: str) -> str:
    return hmac.new(secret.encode(), code.encode(), hashlib.sha256).hexdigest()


def _connect_command_from_text(text: str | None) -> tuple[bool, str | None]:
    if text is None:
        return False, None
    parts = text.strip().split()
    command = parts[0].split("@", 1)[0].casefold()
    if command not in {"/connect", "/start"}:
        return False, None
    if len(parts) != 2:
        return True, None
    code = parts[1]
    if not 16 <= len(code) <= 64:
        return True, None
    if not all(character.isalnum() or character in "-_" for character in code):
        return True, None
    return True, code


def _chat_label(chat: TelegramChat) -> str:
    label = chat.title or chat.first_name or (f"@{chat.username}" if chat.username else None)
    normalized = " ".join(label.split()) if label else "Telegram chat"
    return normalized[:255]


def _rule_matches(rule: AppDestinationRule, event: NotificationEvent) -> bool:
    rating = event.payload.get("rating")
    if not isinstance(rating, int) or not rule.min_rating <= rating <= rule.max_rating:
        return False
    return event.event_type != "review.updated" or rule.notify_edits


def _test_message() -> str:
    sample: Mapping[str, object] = {
        "rating": 5,
        "author_name": "Alex Morgan",
        "title": "Really useful update",
        "body": (
            "The latest version feels faster, and notifications make it much easier "
            "to keep up with feedback."
        ),
        "app_version_name": "2.4.1",
        "locale": "en-US",
    }
    return _format_review_message(
        app_name="Example App",
        event_type="review.created",
        payload=sample,
        footer="Test notification from ReviewCourier — no real review was used.",
    )


def build_test_review_card() -> ReviewCardData:
    return ReviewCardData(
        app_name="Example App",
        title="Really useful update",
        body=(
            "The latest version feels faster, and notifications make it much easier "
            "to keep up with feedback."
        ),
        rating=5,
        author_name="Alex Morgan",
        app_version_name="2.4.1",
        locale="en-US",
        review_date="September 11, 2026",
        is_test=True,
    )


def build_review_card(event: NotificationEvent) -> ReviewCardData:
    payload = cast(Mapping[str, object], event.payload)
    rating_value = payload.get("rating")
    rating = rating_value if isinstance(rating_value, int) and 1 <= rating_value <= 5 else 1
    is_edited = event.event_type == "review.updated"
    return ReviewCardData(
        app_name=event.app.display_name,
        title=_card_text(payload.get("title"), fallback=""),
        body=_card_text(payload.get("body"), fallback="No review text"),
        rating=rating,
        author_name=_card_text(payload.get("author_name"), fallback="Anonymous reviewer"),
        app_version_name=_card_text(payload.get("app_version_name"), fallback="") or None,
        locale=_card_text(payload.get("locale"), fallback="") or None,
        review_date=_review_date(
            payload.get("provider_updated_at" if is_edited else "provider_created_at"),
            event.created_at,
        ),
        is_edited=is_edited,
    )


def _card_text(value: object, *, fallback: str) -> str:
    return value.strip() if isinstance(value, str) and value.strip() else fallback


def _review_message(event: NotificationEvent) -> str:
    return _format_review_message(
        app_name=event.app.display_name,
        event_type=event.event_type,
        payload=cast(Mapping[str, object], event.payload),
    )


def _format_review_message(
    *,
    app_name: str,
    event_type: str,
    payload: Mapping[str, object],
    footer: str | None = None,
) -> str:
    rating_value = payload.get("rating")
    rating = rating_value if isinstance(rating_value, int) else 0
    heading = (
        "Edited Google Play review" if event_type == "review.updated" else "New Google Play review"
    )
    author = _card_text(payload.get("author_name"), fallback="Anonymous reviewer")
    title = _card_text(payload.get("title"), fallback="")
    body = _card_text(payload.get("body"), fallback="No review text")
    metadata = [
        value
        for value in (
            _card_text(payload.get("app_version_name"), fallback=""),
            _card_text(payload.get("locale"), fallback=""),
        )
        if value
    ]
    lines = [heading, app_name, f"{'★' * rating}{'☆' * (5 - rating)} · {author}"]
    if metadata:
        lines.append(" · ".join(metadata))
    if title:
        lines.extend(("", title))
    lines.extend(("", body))
    if footer:
        lines.extend(("", footer))
    text = "\n".join(lines)
    encoded = text.encode("utf-16-le")
    if len(encoded) <= _MAX_TELEGRAM_TEXT * 2:
        return text
    marker = "\n\n[Review excerpt — full review retained in ReviewCourier.]"
    capacity = _MAX_TELEGRAM_TEXT * 2 - len(marker.encode("utf-16-le"))
    return encoded[:capacity].decode("utf-16-le", errors="ignore") + marker


def _review_date(value: object, fallback: datetime) -> str:
    parsed = fallback
    if isinstance(value, str):
        with suppress(ValueError):
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    normalized = _as_utc(parsed)
    return f"{normalized.strftime('%b')} {normalized.day}, {normalized.year}"


def _as_utc(value: datetime) -> datetime:
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)
