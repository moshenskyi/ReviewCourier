from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.providers.domain import ProviderType
from app.providers.models import ProviderConnection


class ProviderConnectionRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def get_google_play_for_workspace(self, workspace_id: UUID) -> ProviderConnection | None:
        return self._session.scalar(
            select(ProviderConnection).where(
                ProviderConnection.workspace_id == workspace_id,
                ProviderConnection.provider == ProviderType.GOOGLE_PLAY.value,
            )
        )

    def add(self, connection: ProviderConnection) -> None:
        self._session.add(connection)

    def delete(self, connection: ProviderConnection) -> None:
        self._session.delete(connection)

    def flush(self) -> None:
        self._session.flush()

    def commit(self) -> None:
        self._session.commit()

    def rollback(self) -> None:
        self._session.rollback()
