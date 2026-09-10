from collections.abc import Mapping
from typing import Any
from uuid import UUID, uuid4

from pydantic import ValidationError
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.providers.domain import ConnectionStatus, ProviderType
from app.providers.errors import PermanentProviderError
from app.providers.google_play.schemas import GoogleOAuthGrant, OAuthCredential
from app.providers.models import ProviderConnection
from app.providers.repository import ProviderConnectionRepository
from app.security.credentials import CredentialCipher, CredentialEncryptionError


def connect_google_play(
    session: Session,
    workspace_id: UUID,
    provider_token: dict[str, Any],
    cipher: CredentialCipher,
) -> ProviderConnection:
    try:
        grant = GoogleOAuthGrant.from_provider_token(provider_token)
    except ValidationError as error:
        raise PermanentProviderError(
            "Google returned an invalid authorization response."
        ) from error
    if not grant.identity.email_verified:
        raise PermanentProviderError("The connected Google account email is not verified.")
    if not grant.credential.grants_google_play():
        raise PermanentProviderError("Google Play review access was not granted.")

    repository = ProviderConnectionRepository(session)
    connection = repository.get_google_play_for_workspace(workspace_id)
    if connection is None:
        if grant.credential.refresh_token is None:
            raise PermanentProviderError(
                "Google did not provide offline access. Reconnect and approve access again."
            )
        connection = ProviderConnection()
        connection.id = uuid4()
        connection.workspace_id = workspace_id
        connection.provider = ProviderType.GOOGLE_PLAY.value
        repository.add(connection)
    elif (
        grant.credential.refresh_token is None
        and connection.provider_account_id == grant.identity.sub
    ):
        existing = decrypt_google_credential(connection, cipher)
        grant.credential.refresh_token = existing.refresh_token
    elif grant.credential.refresh_token is None:
        raise PermanentProviderError(
            "Google did not provide offline access for the selected account. "
            "Reconnect and approve access again."
        )

    connection.provider_account_id = grant.identity.sub
    connection.account_email = grant.identity.email.casefold()
    connection.status = ConnectionStatus.CONNECTED.value
    connection.last_error_code = None
    connection.last_error_message = None
    store_google_credential(connection, grant.credential, cipher)
    try:
        repository.commit()
    except IntegrityError as error:
        repository.rollback()
        raise PermanentProviderError("This Google Play connection could not be saved.") from error
    return connection


def store_google_credential(
    connection: ProviderConnection,
    credential: OAuthCredential,
    cipher: CredentialCipher,
) -> None:
    ciphertext, nonce, key_version = cipher.encrypt(
        credential.model_dump(mode="json"), _credential_aad(connection)
    )
    connection.encrypted_access_data = ciphertext
    connection.credential_nonce = nonce
    connection.encryption_key_version = key_version


def decrypt_google_credential(
    connection: ProviderConnection, cipher: CredentialCipher
) -> OAuthCredential:
    value = cipher.decrypt(
        connection.encrypted_access_data,
        connection.credential_nonce,
        connection.encryption_key_version,
        _credential_aad(connection),
    )
    try:
        return OAuthCredential.model_validate(value)
    except ValidationError as error:
        raise PermanentProviderError("Stored Google credentials are invalid.") from error


def disconnect_google_play(
    session: Session, workspace_id: UUID, cipher: CredentialCipher
) -> str | None:
    repository = ProviderConnectionRepository(session)
    connection = repository.get_google_play_for_workspace(workspace_id)
    if connection is None:
        return None
    token: str | None = None
    try:
        credential = decrypt_google_credential(connection, cipher)
        token = credential.refresh_token or credential.access_token
    except (CredentialEncryptionError, PermanentProviderError):
        # Local deletion must still succeed if ciphertext is damaged or a retired key is missing.
        token = None
    repository.delete(connection)
    repository.commit()
    return token


def _credential_aad(connection: ProviderConnection) -> bytes:
    return (
        f"provider-connection:{connection.id}:{connection.workspace_id}:"
        f"{ProviderType.GOOGLE_PLAY.value}"
    ).encode()


def credential_cipher_from_config(config: Mapping[str, Any]) -> CredentialCipher:
    encoded_keys = config["CREDENTIAL_ENCRYPTION_KEYS"]
    active_version = config["CREDENTIAL_ENCRYPTION_ACTIVE_VERSION"]
    if not isinstance(encoded_keys, str) or not isinstance(active_version, int):
        raise RuntimeError("Credential encryption is not configured correctly.")
    return CredentialCipher(encoded_keys, active_version)
