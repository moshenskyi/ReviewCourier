from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.reviews.models import NotificationEvent, Review


class ReviewRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def get_by_external_id(self, app_id: UUID, provider: str, external_id: str) -> Review | None:
        return self._session.scalar(
            select(Review).where(
                Review.app_id == app_id,
                Review.provider == provider,
                Review.external_id == external_id,
            )
        )

    def add_review(self, review: Review) -> None:
        self._session.add(review)

    def add_event(
        self,
        review: Review,
        event_type: str,
        content_hash: str,
        revision_key: str,
        payload: dict[str, object],
        now: datetime,
    ) -> NotificationEvent:
        event = NotificationEvent()
        event.id = uuid4()
        event.app_id = review.app_id
        event.review = review
        event.event_type = event_type
        event.content_hash = content_hash
        event.revision_key = revision_key
        event.payload = payload
        event.created_at = now
        self._session.add(event)
        return event

    def flush(self) -> None:
        self._session.flush()
