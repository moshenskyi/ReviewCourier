import re
from datetime import UTC, datetime
from typing import Protocol
from uuid import UUID, uuid4

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.apps.domain import AppStatus
from app.apps.forms import PACKAGE_PATTERN
from app.apps.models import MobileApp
from app.apps.repository import AppRepository
from app.clock import utc_now
from app.destinations.service import enable_default_rules_for_app
from app.providers.domain import ConnectionStatus, ProviderType
from app.providers.errors import ConnectionNeedsAttentionError, PermanentProviderError
from app.providers.google_play.schemas import OAuthCredential
from app.providers.models import ProviderConnection
from app.providers.repository import ProviderConnectionRepository
from app.providers.service import decrypt_google_credential, store_google_credential
from app.security.credentials import CredentialCipher


class ReviewsAccessVerifier(Protocol):
    def verify_package_access(self, access_token: str, package_name: str) -> None: ...


class TokenRefresher(Protocol):
    def refresh(self, refresh_token: str) -> OAuthCredential: ...


def verify_and_add_google_play_app(
    session: Session,
    workspace_id: UUID,
    package_name_value: str,
    cipher: CredentialCipher,
    verifier: ReviewsAccessVerifier,
    token_refresher: TokenRefresher,
) -> MobileApp:
    package_name = package_name_value.strip()
    if len(package_name) > 255 or re.fullmatch(PACKAGE_PATTERN, package_name) is None:
        raise PermanentProviderError("Enter a valid Android package name.")

    connections = ProviderConnectionRepository(session)
    connection = connections.get_google_play_for_workspace(workspace_id)
    if connection is None:
        raise ConnectionNeedsAttentionError("Connect Google Play before adding an app.")

    credential = decrypt_google_credential(connection, cipher)
    if _is_expired(credential):
        if credential.refresh_token is None:
            _mark_needs_attention(connection, connections, "oauth_refresh_required")
            raise ConnectionNeedsAttentionError("Reconnect Google Play to continue.")
        try:
            refreshed = token_refresher.refresh(credential.refresh_token)
        except ConnectionNeedsAttentionError:
            _mark_needs_attention(connection, connections, "oauth_refresh_required")
            raise
        refreshed.refresh_token = refreshed.refresh_token or credential.refresh_token
        refreshed.scope = refreshed.scope or credential.scope
        credential = refreshed
        store_google_credential(connection, credential, cipher)
        connections.commit()

    try:
        verifier.verify_package_access(credential.access_token, package_name)
    except ConnectionNeedsAttentionError:
        _mark_needs_attention(connection, connections, "package_access_denied")
        raise

    repository = AppRepository(session)
    mobile_app = repository.get_by_package(workspace_id, package_name)
    if mobile_app is None:
        mobile_app = MobileApp()
        mobile_app.id = uuid4()
        mobile_app.workspace_id = workspace_id
        mobile_app.provider_connection_id = connection.id
        mobile_app.provider = ProviderType.GOOGLE_PLAY.value
        mobile_app.package_name = package_name
        mobile_app.display_name = package_name
        repository.add(mobile_app)
    mobile_app.status = AppStatus.CONNECTED.value
    mobile_app.next_poll_at = utc_now()
    mobile_app.last_verified_at = utc_now()
    connection.status = ConnectionStatus.CONNECTED.value
    connection.last_error_code = None
    connection.last_error_message = None
    enable_default_rules_for_app(session, mobile_app)
    try:
        repository.commit()
    except IntegrityError as error:
        repository.rollback()
        raise PermanentProviderError("That package is already connected.") from error
    return mobile_app


def _is_expired(credential: OAuthCredential) -> bool:
    if credential.expires_at is None:
        return False
    return credential.expires_at <= datetime.now(UTC).timestamp() + 30


def _mark_needs_attention(
    connection: ProviderConnection,
    repository: ProviderConnectionRepository,
    error_code: str,
) -> None:
    connection.status = ConnectionStatus.NEEDS_ATTENTION.value
    connection.last_error_code = error_code
    connection.last_error_message = "Reconnect Google Play or review package permissions."
    repository.commit()
