import html
from contextlib import suppress
from dataclasses import dataclass
from datetime import UTC, datetime

from flask import render_template

from app.destinations.domain import EmailMessage, SlackMessage
from app.reviews.models import NotificationEvent

_EXCERPT = "\n\n[Excerpt — full review retained in ReviewCourier.]"


@dataclass(frozen=True, slots=True)
class _ReviewNotification:
    heading: str
    app_name: str
    rating: int
    author: str
    date: str
    title: str
    body: str
    version: str
    language: str
    footer: str = ""

    @property
    def metadata(self) -> str:
        return "\n".join(
            item
            for item in (
                f"{'★' * self.rating}{'☆' * (5 - self.rating)} · {self.author}",
                self.date,
                f"Version {self.version}" if self.version else "",
                f"Language {self.language}" if self.language else "",
            )
            if item
        )

    @property
    def text(self) -> str:
        return "\n\n".join(
            item
            for item in (
                self.heading,
                self.app_name,
                self.metadata,
                self.title,
                self.body,
                self.footer,
                "ReviewCourier",
            )
            if item
        )


def _content(event: NotificationEvent | None) -> _ReviewNotification:
    if event is None:
        return _ReviewNotification(
            heading="Test notification",
            app_name="Example App",
            rating=5,
            author="Alex Morgan",
            date="Review date: Sep 11, 2026 · UTC",
            title="Really useful update",
            body=(
                "The latest version feels faster, and notifications make it much easier "
                "to keep up with feedback."
            ),
            version="2.4.1",
            language="en-US",
            footer="Test notification from ReviewCourier — no real review was used.",
        )
    payload = event.payload

    def text(key: str, fallback: str = "") -> str:
        value = payload.get(key)
        return value.strip() if isinstance(value, str) and value.strip() else fallback

    edited = event.event_type == "review.updated"
    date = event.created_at
    date_value = (
        payload.get("provider_updated_at")
        if edited
        else payload.get("provider_created_at") or payload.get("provider_updated_at")
    )
    if isinstance(date_value, str):
        with suppress(ValueError):
            date = datetime.fromisoformat(date_value.replace("Z", "+00:00"))
    date = date.replace(tzinfo=UTC) if date.tzinfo is None else date.astimezone(UTC)
    rating = payload.get("rating")
    version = text("app_version_name") or text("app_version_code")
    return _ReviewNotification(
        heading="Edited Google Play review" if edited else "New Google Play review",
        app_name=event.app.display_name,
        rating=rating if isinstance(rating, int) and 1 <= rating <= 5 else 1,
        author=text("author_name", "Anonymous reviewer"),
        date=f"{'Edited' if edited else 'Review'} date: {date:%b %d, %Y %H:%M} UTC",
        title=text("title"),
        body=text("body", "No review text"),
        version=version,
        language=text("locale"),
    )


def _slack_text(value: str, limit: int) -> str:
    escaped = html.escape(value, quote=False)
    encoded = escaped.encode("utf-16-le")
    if len(encoded) <= limit * 2:
        return escaped
    capacity = limit * 2 - len(_EXCERPT.encode("utf-16-le"))
    excerpt = encoded[:capacity].decode("utf-16-le", errors="ignore")
    # Do not split an escaped control character at the provider's text limit.
    if excerpt.rfind("&") > excerpt.rfind(";"):
        excerpt = excerpt[: excerpt.rfind("&")]
    return excerpt + _EXCERPT


def _slack_literal_text(value: str) -> str:
    encoded = value.encode("utf-16-le")
    if len(encoded) <= 6000:
        return value
    capacity = 6000 - len(_EXCERPT.encode("utf-16-le"))
    return encoded[:capacity].decode("utf-16-le", errors="ignore") + _EXCERPT


def _slack_text_block(value: str, *, bold: bool = False) -> dict[str, object]:
    element: dict[str, object] = {"type": "text", "text": _slack_literal_text(value)}
    if bold:
        element["style"] = {"bold": True}
    return {
        "type": "rich_text",
        "elements": [{"type": "rich_text_section", "elements": [element]}],
    }


def build_slack_message(webhook_url: str, event: NotificationEvent | None) -> SlackMessage:
    content = _content(event)
    blocks: list[dict[str, object]] = [
        {
            "type": "context",
            "elements": [{"type": "plain_text", "text": content.heading, "emoji": False}],
        }
    ]
    card_blocks = [
        _slack_text_block(content.app_name, bold=True),
        _slack_text_block(
            f"{'⭐' * content.rating}{'☆' * (5 - content.rating)}  "
            f"{content.rating}/5 · {content.author}"
        ),
    ]
    if content.title:
        card_blocks.append(_slack_text_block(content.title, bold=True))
    card_blocks.append(_slack_text_block(content.body))
    metadata = " · ".join(
        value
        for value in (
            content.date,
            f"Version {content.version}" if content.version else "",
            f"Language {content.language}" if content.language else "",
        )
        if value
    )
    for value in (metadata, content.footer):
        if value:
            card_blocks.append(
                {
                    "type": "context",
                    "elements": [
                        {"type": "plain_text", "text": _slack_text(value, 2000), "emoji": False}
                    ],
                }
            )
    color = ("#dc2626", "#dc2626", "#d97706", "#16a34a", "#16a34a")[content.rating - 1]
    return SlackMessage(
        webhook_url,
        _slack_text(content.text, 4000),
        blocks,
        [{"color": color, "blocks": card_blocks}],
    )


def build_review_email(
    email: str, idempotency_key: str, event: NotificationEvent | None
) -> EmailMessage:
    content = _content(event)
    app_name = " ".join(content.app_name.split())[:150]
    return EmailMessage(
        email=email,
        subject=f"ReviewCourier · {app_name} · {content.heading}",
        text=content.text,
        idempotency_key=idempotency_key,
        html=render_template("destinations/review_email.html", review=content),
    )
