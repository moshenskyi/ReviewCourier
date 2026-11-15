from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.auth.models import EmailVerificationChallenge, PasswordResetChallenge, User
from app.clock import utc_now


class AuthRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def get_user_by_id(self, user_id: UUID) -> User | None:
        return self._session.get(User, user_id)

    def get_user_by_email(self, email: str) -> User | None:
        return self._session.scalar(select(User).where(User.email == email))

    def lock_user(self, user_id: UUID) -> User | None:
        return self._session.scalar(
            select(User)
            .where(User.id == user_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )

    def get_reset_challenge(self, challenge_id: UUID) -> PasswordResetChallenge | None:
        return self._session.get(PasswordResetChallenge, challenge_id, populate_existing=True)

    def get_reset_challenge_by_hash(self, token_hash: str) -> PasswordResetChallenge | None:
        return self._session.scalar(
            select(PasswordResetChallenge).where(PasswordResetChallenge.token_hash == token_hash)
        )

    def delete_reset_challenges(self, user_id: UUID) -> None:
        self._session.execute(
            delete(PasswordResetChallenge).where(PasswordResetChallenge.user_id == user_id)
        )

    def consume_reset_challenge(self, challenge_id: UUID, token_hash: str) -> bool:
        return (
            self._session.scalar(
                delete(PasswordResetChallenge)
                .where(
                    PasswordResetChallenge.id == challenge_id,
                    PasswordResetChallenge.token_hash == token_hash,
                    PasswordResetChallenge.expires_at > utc_now(),
                )
                .returning(PasswordResetChallenge.id)
                .execution_options(synchronize_session="fetch")
            )
            is not None
        )

    def get_verification_challenge(self, user_id: UUID) -> EmailVerificationChallenge | None:
        return self._session.scalar(
            select(EmailVerificationChallenge).where(EmailVerificationChallenge.user_id == user_id)
        )

    def add(self, instance: object) -> None:
        self._session.add(instance)

    def delete(self, instance: object) -> None:
        self._session.delete(instance)

    def flush(self) -> None:
        self._session.flush()

    def commit(self) -> None:
        self._session.commit()

    def rollback(self) -> None:
        self._session.rollback()
