from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.apps.models import MobileApp
from app.providers.domain import ProviderType


class AppRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def list_for_workspace(self, workspace_id: UUID) -> list[MobileApp]:
        return list(
            self._session.scalars(
                select(MobileApp)
                .where(MobileApp.workspace_id == workspace_id)
                .order_by(MobileApp.created_at)
            )
        )

    def get_by_package(self, workspace_id: UUID, package_name: str) -> MobileApp | None:
        return self._session.scalar(
            select(MobileApp).where(
                MobileApp.workspace_id == workspace_id,
                MobileApp.provider == ProviderType.GOOGLE_PLAY.value,
                MobileApp.package_name == package_name,
            )
        )

    def add(self, app: MobileApp) -> None:
        self._session.add(app)

    def commit(self) -> None:
        self._session.commit()

    def rollback(self) -> None:
        self._session.rollback()
