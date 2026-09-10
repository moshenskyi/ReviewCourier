import base64
import binascii
import json
import secrets
from collections.abc import Mapping
from typing import Any, cast

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM


class CredentialEncryptionError(Exception):
    """Raised when credential configuration or ciphertext is invalid."""


class CredentialCipher:
    """Versioned AES-GCM encryption for provider credential envelopes."""

    def __init__(self, encoded_keys: str, active_version: int) -> None:
        self._keys = self._parse_keys(encoded_keys)
        if active_version not in self._keys:
            raise CredentialEncryptionError("The active credential key version is unavailable.")
        self.active_version = active_version

    def encrypt(self, value: Mapping[str, Any], associated_data: bytes) -> tuple[bytes, bytes, int]:
        nonce = secrets.token_bytes(12)
        plaintext = json.dumps(value, separators=(",", ":"), sort_keys=True).encode()
        ciphertext = AESGCM(self._keys[self.active_version]).encrypt(
            nonce, plaintext, associated_data
        )
        return ciphertext, nonce, self.active_version

    def decrypt(
        self,
        ciphertext: bytes,
        nonce: bytes,
        key_version: int,
        associated_data: bytes,
    ) -> dict[str, Any]:
        key = self._keys.get(key_version)
        if key is None:
            raise CredentialEncryptionError("The credential key version is unavailable.")
        try:
            plaintext = AESGCM(key).decrypt(nonce, ciphertext, associated_data)
            value = cast(object, json.loads(plaintext))
        except (InvalidTag, UnicodeDecodeError, json.JSONDecodeError) as error:
            raise CredentialEncryptionError("Stored credentials could not be decrypted.") from error
        if not isinstance(value, dict):
            raise CredentialEncryptionError("Stored credentials have an invalid shape.")
        mapping = cast(dict[object, object], value)
        if not all(isinstance(item_key, str) for item_key in mapping):
            raise CredentialEncryptionError("Stored credentials have an invalid shape.")
        return cast(dict[str, Any], value)

    @staticmethod
    def _parse_keys(value: str) -> dict[int, bytes]:
        keys: dict[int, bytes] = {}
        try:
            for entry in value.split(","):
                version_text, encoded_key = entry.strip().split(":", 1)
                key = base64.urlsafe_b64decode(encoded_key.encode())
                version = int(version_text)
                if version < 1 or len(key) != 32 or version in keys:
                    raise ValueError
                keys[version] = key
        except (ValueError, binascii.Error) as error:
            raise CredentialEncryptionError(
                "Credential keys must be unique positive versions with 32-byte base64 keys."
            ) from error
        if not keys:
            raise CredentialEncryptionError("At least one credential key is required.")
        return keys
