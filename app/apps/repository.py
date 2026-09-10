from datetime import datetime, timedelta
from uuid import UUID, uuid4

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.apps.domain import AppStatus, PollClaim
from app.apps.models import MobileApp
from app.providers.domain import ConnectionStatus, ProviderType
from app.providers.models import ProviderConnection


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

    def claim_due(
        self,
        now: datetime,
        *,
        limit: int,
        lease_duration: timedelta,
    ) -> list[PollClaim]:
        due_apps = list(
            self._session.scalars(
                select(MobileApp)
                .join(ProviderConnection)
                .where(
                    MobileApp.status.in_((AppStatus.CONNECTED.value, AppStatus.RETRYING.value)),
                    ProviderConnection.status.in_(
                        (ConnectionStatus.CONNECTED.value, ConnectionStatus.RETRYING.value)
                    ),
                    or_(MobileApp.next_poll_at.is_(None), MobileApp.next_poll_at <= now),
                    or_(
                        MobileApp.poll_lease_expires_at.is_(None),
                        MobileApp.poll_lease_expires_at <= now,
                    ),
                )
                .order_by(MobileApp.next_poll_at.asc().nullsfirst(), MobileApp.created_at)
                .limit(limit)
                .with_for_update(skip_locked=True)
            )
        )
        claims: list[PollClaim] = []
        for mobile_app in due_apps:
            lease_token = uuid4()
            mobile_app.poll_lease_token = lease_token
            mobile_app.poll_lease_expires_at = now + lease_duration
            claims.append(PollClaim(app_id=mobile_app.id, lease_token=lease_token))
        self._session.commit()
        return claims

    def get_claimed(self, app_id: UUID, lease_token: UUID, now: datetime) -> MobileApp | None:
        return self._session.scalar(
            select(MobileApp)
            .where(
                MobileApp.id == app_id,
                MobileApp.poll_lease_token == lease_token,
                MobileApp.poll_lease_expires_at > now,
            )
            .with_for_update()
        )

    def get_claimed_without_lock(
        self, app_id: UUID, lease_token: UUID, now: datetime
    ) -> MobileApp | None:
        return self._session.scalar(
            select(MobileApp).where(
                MobileApp.id == app_id,
                MobileApp.poll_lease_token == lease_token,
                MobileApp.poll_lease_expires_at > now,
            )
        )

    def release_claim(self, app_id: UUID, lease_token: UUID) -> bool:
        mobile_app = self._session.scalar(
            select(MobileApp)
            .where(
                MobileApp.id == app_id,
                MobileApp.poll_lease_token == lease_token,
            )
            .with_for_update()
        )
        if mobile_app is None:
            self._session.rollback()
            return False
        mobile_app.poll_lease_token = None
        mobile_app.poll_lease_expires_at = None
        self._session.commit()
        return True

    def add(self, app: MobileApp) -> None:
        self._session.add(app)

    def commit(self) -> None:
        self._session.commit()

    def rollback(self) -> None:
        self._session.rollback()
