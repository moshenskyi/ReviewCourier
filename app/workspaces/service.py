from uuid import UUID

from sqlalchemy.orm import Session

from app.workspaces.models import Workspace
from app.workspaces.repository import WorkspaceRepository


def get_user_workspace(session: Session, user_id: UUID) -> Workspace | None:
    return WorkspaceRepository(session).first_for_user(user_id)


def get_workspace_for_member(
    session: Session, workspace_id: UUID, user_id: UUID
) -> Workspace | None:
    return WorkspaceRepository(session).get_for_member(workspace_id, user_id)
