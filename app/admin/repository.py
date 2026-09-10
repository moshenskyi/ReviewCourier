from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.auth.models import User
from app.workspaces.models import Workspace


@dataclass(frozen=True, slots=True)
class AdminCounts:
    users: int
    verified_users: int
    workspaces: int


def load_admin_counts(session: Session) -> AdminCounts:
    users = session.scalar(select(func.count()).select_from(User)) or 0
    verified = (
        session.scalar(
            select(func.count()).select_from(User).where(User.email_verified_at.is_not(None))
        )
        or 0
    )
    workspaces = session.scalar(select(func.count()).select_from(Workspace)) or 0
    return AdminCounts(users=users, verified_users=verified, workspaces=workspaces)
