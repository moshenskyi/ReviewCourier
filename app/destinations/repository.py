from datetime import datetime, timedelta
from uuid import UUID, uuid4

from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session, joinedload

from app.destinations.domain import DeliveryClaim, DeliveryStatus
from app.destinations.models import (
    AppDestinationRule,
    Delivery,
    Destination,
    TelegramConnectCode,
    TelegramUpdateReceipt,
)
from app.reviews.models import NotificationEvent


class DestinationRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def get_telegram_for_workspace(self, workspace_id: UUID) -> Destination | None:
        return self.get_for_workspace(workspace_id, "telegram")

    def get_for_workspace(
        self, workspace_id: UUID, destination_type: str, *, for_update: bool = False
    ) -> Destination | None:
        statement = select(Destination).where(
            Destination.workspace_id == workspace_id,
            Destination.type == destination_type,
        )
        if for_update:
            statement = statement.with_for_update().execution_options(populate_existing=True)
        return self._session.scalar(statement)

    def list_for_workspace(self, workspace_id: UUID) -> list[Destination]:
        return list(
            self._session.scalars(
                select(Destination)
                .where(Destination.workspace_id == workspace_id)
                .order_by(Destination.created_at)
            )
        )

    def get_connect_code_for_workspace(self, workspace_id: UUID) -> TelegramConnectCode | None:
        return self._session.scalar(
            select(TelegramConnectCode).where(TelegramConnectCode.workspace_id == workspace_id)
        )

    def get_connect_code_by_hash(
        self, code_hash: str, *, for_update: bool = False
    ) -> TelegramConnectCode | None:
        statement = select(TelegramConnectCode).where(TelegramConnectCode.code_hash == code_hash)
        if for_update:
            statement = statement.with_for_update()
        return self._session.scalar(statement)

    def get_rule(self, app_id: UUID, destination_id: UUID) -> AppDestinationRule | None:
        return self._session.scalar(
            select(AppDestinationRule).where(
                AppDestinationRule.app_id == app_id,
                AppDestinationRule.destination_id == destination_id,
            )
        )

    def list_rules_for_apps(self, app_ids: tuple[UUID, ...]) -> list[AppDestinationRule]:
        if not app_ids:
            return []
        return list(
            self._session.scalars(
                select(AppDestinationRule)
                .options(joinedload(AppDestinationRule.destination))
                .where(AppDestinationRule.app_id.in_(app_ids), AppDestinationRule.enabled.is_(True))
            )
        )

    def update_seen(self, update_id: int) -> bool:
        if self._session.get(TelegramUpdateReceipt, update_id) is not None:
            return True
        receipt = TelegramUpdateReceipt()
        receipt.update_id = update_id
        self._session.add(receipt)
        return False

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


class DeliveryRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, delivery: Delivery) -> None:
        self._session.add(delivery)

    def get_type_for_delivery(self, delivery_id: UUID) -> str | None:
        return self._session.scalar(
            select(Destination.type).join(Delivery).where(Delivery.id == delivery_id)
        )

    def get_existing(self, event_id: UUID, destination_id: UUID) -> Delivery | None:
        return self._session.scalar(
            select(Delivery).where(
                Delivery.event_id == event_id,
                Delivery.destination_id == destination_id,
            )
        )

    def claim_due(
        self, now: datetime, *, limit: int, lease_duration: timedelta
    ) -> list[DeliveryClaim]:
        due = list(
            self._session.scalars(
                select(Delivery)
                .join(Destination)
                .where(
                    or_(
                        Destination.status.in_(("connected", "retrying")),
                        and_(
                            Destination.status == "pending_verification",
                            Delivery.email_verification_id.is_not(None),
                        ),
                    ),
                    or_(
                        and_(
                            Delivery.status.in_(("queued", "retrying")),
                            Delivery.available_at <= now,
                            or_(
                                Delivery.lease_expires_at.is_(None),
                                Delivery.lease_expires_at <= now,
                            ),
                        ),
                        and_(
                            Delivery.status == DeliveryStatus.SENDING.value,
                            Delivery.lease_expires_at <= now,
                        ),
                    ),
                )
                .order_by(Delivery.available_at, Delivery.created_at)
                .limit(limit)
                .with_for_update(skip_locked=True)
            )
        )
        claims: list[DeliveryClaim] = []
        for delivery in due:
            lease_token = uuid4()
            if delivery.status == DeliveryStatus.SENDING.value:
                delivery.status = DeliveryStatus.QUEUED.value
            delivery.lease_token = lease_token
            delivery.lease_expires_at = now + lease_duration
            claims.append(DeliveryClaim(delivery.id, lease_token))
        self._session.commit()
        return claims

    def get_claimed(
        self, delivery_id: UUID, lease_token: UUID, *, for_update: bool = False
    ) -> Delivery | None:
        statement = select(Delivery)
        statement = statement.options(
            joinedload(Delivery.destination),
            joinedload(Delivery.event).joinedload(NotificationEvent.app),
        ).where(Delivery.id == delivery_id, Delivery.lease_token == lease_token)
        if for_update:
            statement = statement.with_for_update(of=Delivery).execution_options(
                populate_existing=True
            )
        return self._session.scalar(statement)

    def release_claim(self, delivery_id: UUID, lease_token: UUID) -> bool:
        delivery = self._session.scalar(
            select(Delivery)
            .where(Delivery.id == delivery_id, Delivery.lease_token == lease_token)
            .with_for_update()
        )
        if delivery is None:
            self._session.rollback()
            return False
        delivery.lease_token = None
        delivery.lease_expires_at = None
        if delivery.status == DeliveryStatus.SENDING.value:
            delivery.status = DeliveryStatus.QUEUED.value
        self._session.commit()
        return True

    def list_for_workspace(self, workspace_id: UUID, limit: int = 100) -> list[Delivery]:
        return list(
            self._session.scalars(
                select(Delivery)
                .join(Destination)
                .options(
                    joinedload(Delivery.destination),
                    joinedload(Delivery.event).joinedload(NotificationEvent.app),
                )
                .where(Destination.workspace_id == workspace_id)
                .order_by(Delivery.created_at.desc())
                .limit(limit)
            ).unique()
        )
