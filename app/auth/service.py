import hashlib
import hmac
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from argon2.low_level import Type
from email_validator import EmailNotValidError, validate_email
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth.models import EmailVerificationChallenge, User
from app.auth.repository import AuthRepository
from app.clock import utc_now
from app.workspaces.domain import WorkspaceRole
from app.workspaces.models import Workspace, WorkspaceMember
from app.workspaces.repository import WorkspaceRepository


class AuthError(Exception):
    """Stable base error for account use cases."""


class InvalidRegistrationError(AuthError):
    pass


class EmailAlreadyRegisteredError(AuthError):
    pass


class InvalidVerificationCodeError(AuthError):
    pass


@dataclass(frozen=True, slots=True)
class RegistrationData:
    email: str
    password: str
    workspace_name: str
    timezone: str = "UTC"


@dataclass(frozen=True, slots=True)
class VerificationIssue:
    code: str
    challenge_id: UUID


class PasswordService:
    def __init__(self) -> None:
        self._hasher = PasswordHasher(
            time_cost=3,
            memory_cost=65536,
            parallelism=4,
            hash_len=32,
            salt_len=16,
            type=Type.ID,
        )
        self._dummy_hash = self._hasher.hash("reviewcourier-dummy-password")

    def hash(self, password: str) -> str:
        return self._hasher.hash(password)

    def verify(self, password_hash: str | None, password: str) -> bool:
        candidate_hash = password_hash or self._dummy_hash
        try:
            return self._hasher.verify(candidate_hash, password) and password_hash is not None
        except (InvalidHashError, VerificationError):
            return False

    def needs_rehash(self, password_hash: str) -> bool:
        return self._hasher.check_needs_rehash(password_hash)


passwords = PasswordService()


def normalize_email(value: str) -> str:
    try:
        result = validate_email(value.strip(), check_deliverability=False)
    except EmailNotValidError as error:
        raise InvalidRegistrationError("Enter a valid email address.") from error
    return result.normalized.casefold()


def register_account(session: Session, data: RegistrationData) -> User:
    email = normalize_email(data.email)
    workspace_name = " ".join(data.workspace_name.split())
    if len(data.password) < 12 or len(data.password) > 128:
        raise InvalidRegistrationError("Password must be between 12 and 128 characters.")
    if not workspace_name or len(workspace_name) > 120:
        raise InvalidRegistrationError("Workspace name must be between 1 and 120 characters.")

    auth = AuthRepository(session)
    workspaces = WorkspaceRepository(session)
    if auth.get_user_by_email(email) is not None:
        raise EmailAlreadyRegisteredError("An account with this email already exists.")

    user = User()
    user.email = email
    user.password_hash = passwords.hash(data.password)
    user.timezone = data.timezone
    try:
        auth.add(user)
        auth.flush()
        workspace = Workspace()
        workspace.name = workspace_name
        workspace.owner_user_id = user.id
        workspaces.add(workspace)
        auth.flush()
        membership = WorkspaceMember()
        membership.workspace_id = workspace.id
        membership.user_id = user.id
        membership.role = WorkspaceRole.OWNER.value
        workspaces.add(membership)
        auth.commit()
    except IntegrityError as error:
        auth.rollback()
        raise EmailAlreadyRegisteredError("An account with this email already exists.") from error
    return user


def authenticate(session: Session, email_value: str, password: str) -> User | None:
    try:
        email = normalize_email(email_value)
    except InvalidRegistrationError:
        passwords.verify(None, password)
        return None

    auth = AuthRepository(session)
    user = auth.get_user_by_email(email)
    stored_hash = user.password_hash if user is not None else None
    if not passwords.verify(stored_hash, password):
        return None
    if user is None or stored_hash is None:
        return None
    if passwords.needs_rehash(stored_hash):
        user.password_hash = passwords.hash(password)
        auth.commit()
    return user


def issue_verification_challenge(
    session: Session,
    user: User,
    signing_secret: str,
    lifetime: timedelta = timedelta(minutes=30),
) -> VerificationIssue:
    auth = AuthRepository(session)
    code = f"{secrets.randbelow(100_000_000):08d}"
    challenge_id = uuid4()
    challenge = auth.get_verification_challenge(user.id)
    if challenge is None:
        challenge = EmailVerificationChallenge()
        challenge.user_id = user.id
        auth.add(challenge)
    challenge.id = challenge_id
    challenge.code_hash = _verification_hash(signing_secret, user.id, code)
    challenge.expires_at = utc_now() + lifetime
    challenge.attempt_count = 0
    challenge.created_at = utc_now()
    auth.commit()
    return VerificationIssue(code=code, challenge_id=challenge_id)


def verify_email_code(session: Session, user: User, code: str, signing_secret: str) -> None:
    if user.is_verified:
        return
    auth = AuthRepository(session)
    challenge = auth.get_verification_challenge(user.id)
    if challenge is None or challenge.attempt_count >= 10:
        raise InvalidVerificationCodeError("The verification code is invalid or expired.")

    expires_at = challenge.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=UTC)
    if expires_at <= datetime.now(UTC):
        auth.delete(challenge)
        auth.commit()
        raise InvalidVerificationCodeError("The verification code is invalid or expired.")

    expected = _verification_hash(signing_secret, user.id, code.strip())
    if not hmac.compare_digest(challenge.code_hash, expected):
        challenge.attempt_count += 1
        auth.commit()
        raise InvalidVerificationCodeError("The verification code is invalid or expired.")

    user.email_verified_at = utc_now()
    auth.delete(challenge)
    auth.commit()


def _verification_hash(signing_secret: str, user_id: UUID, code: str) -> str:
    message = f"{user_id}:{code}".encode()
    return hmac.new(signing_secret.encode(), message, hashlib.sha256).hexdigest()
