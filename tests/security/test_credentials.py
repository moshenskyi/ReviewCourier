import pytest

from app.security.credentials import CredentialCipher, CredentialEncryptionError

KEYS = "1:cmV2aWV3Y291cmllci1sb2NhbC1rZXktMzJieXRlcyE="


def test_credentials_are_authenticated_and_bound_to_context() -> None:
    cipher = CredentialCipher(KEYS, active_version=1)
    ciphertext, nonce, version = cipher.encrypt({"access_token": "secret-token"}, b"workspace:one")

    assert b"secret-token" not in ciphertext
    assert cipher.decrypt(ciphertext, nonce, version, b"workspace:one") == {
        "access_token": "secret-token"
    }
    with pytest.raises(CredentialEncryptionError):
        cipher.decrypt(ciphertext, nonce, version, b"workspace:two")


def test_credential_key_configuration_requires_32_byte_versioned_keys() -> None:
    with pytest.raises(CredentialEncryptionError):
        CredentialCipher("1:dG9vLXNob3J0", active_version=1)
