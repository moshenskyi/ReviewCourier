from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.workspaces.models import Workspace, WorkspaceMember


class WorkspaceRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, instance: object) -> None:
        self._session.add(instance)

    def first_for_user(self, user_id: UUID) -> Workspace | None:
        return self._session.scalar(
            select(Workspace)
            .join(WorkspaceMember)
            .where(WorkspaceMember.user_id == user_id)
            .order_by(Workspace.created_at)
            .limit(1)
        )

    def get_for_member(self, workspace_id: UUID, user_id: UUID) -> Workspace | None:
        return self._session.scalar(
            select(Workspace)
            .join(WorkspaceMember)
            .where(
                Workspace.id == workspace_id,
                WorkspaceMember.user_id == user_id,
            )
        )
