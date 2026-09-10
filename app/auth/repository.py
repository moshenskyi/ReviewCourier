from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.models import EmailVerificationChallenge, User


class AuthRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def get_user_by_id(self, user_id: UUID) -> User | None:
        return self._session.get(User, user_id)

    def get_user_by_email(self, email: str) -> User | None:
        return self._session.scalar(select(User).where(User.email == email))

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
