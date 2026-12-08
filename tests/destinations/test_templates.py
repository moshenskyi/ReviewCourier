import html
from datetime import UTC, datetime
from html.parser import HTMLParser
from typing import Any, cast

import pytest
from flask import Flask

from app.apps.models import MobileApp
from app.destinations.domain import SlackMessage
from app.destinations.templates import build_review_email, build_slack_message
from app.reviews.models import NotificationEvent


def _block_text(block: dict[str, object]) -> str:
    value = cast(dict[str, Any], block)
    if value["type"] == "context":
        assert value["elements"][0]["type"] == "plain_text"
        return cast(str, value["elements"][0]["text"])
    assert value["type"] == "rich_text"
    assert len(value["elements"]) == 1
    section = value["elements"][0]
    assert section["type"] == "rich_text_section"
    assert len(section["elements"]) == 1
    element = section["elements"][0]
    assert set(element) <= {"type", "text", "style"}
    assert element["type"] == "text"
    assert element.get("style", {"bold": True}) == {"bold": True}
    return cast(str, element["text"])


def _slack_blocks(message: SlackMessage) -> list[dict[str, object]]:
    assert len(message.attachments) == 1
    return message.blocks + cast(list[dict[str, object]], message.attachments[0]["blocks"])


def _event(**payload: object) -> NotificationEvent:
    event = NotificationEvent()
    event.app = MobileApp()
    event.app.display_name = "My App"
    event.event_type = "review.created"
    event.created_at = datetime(2026, 11, 15, 10, tzinfo=UTC)
    event.payload = {
        "rating": 4,
        "author_name": "Alex",
        "title": "A useful app",
        "body": "Line one\nLine two 😀 中文 العربية",
        "app_version_name": "2.4.1",
        "locale": "uk",
        "provider_created_at": "2026-11-14T12:30:00Z",
        "provider_updated_at": "2026-11-15T12:30:00+02:00",
        **payload,
    }
    return event


@pytest.mark.parametrize("edited", [False, True])
def test_templates_use_snapshot_content_metadata_and_utc_dates(app: Flask, edited: bool) -> None:
    event = _event()
    if edited:
        event.event_type = "review.updated"
    with app.app_context():
        slack = build_slack_message("https://hooks.slack.com/example", event)
        email = build_review_email("reviews@example.com", "delivery-123", event)
    heading = "Edited Google Play review" if edited else "New Google Play review"
    date = (
        "Edited date: Nov 15, 2026 10:30 UTC" if edited else "Review date: Nov 14, 2026 12:30 UTC"
    )
    for value in (slack.text, email.text, email.html or ""):
        for expected in (
            heading,
            "My App",
            "★★★★☆",
            "Alex",
            "A useful app",
            "Version 2.4.1",
            "Language uk",
            "Line one\nLine two 😀 中文 العربية",
            date,
        ):
            assert expected in value
    assert email.subject == f"ReviewCourier · My App · {heading}"
    assert email.idempotency_key == "delivery-123"


@pytest.mark.parametrize("value", [None, "", "invalid-date"])
def test_missing_metadata_and_dates_have_readable_defaults(app: Flask, value: object) -> None:
    event = _event(
        author_name=None,
        title=None,
        body="",
        app_version_name=None,
        locale=None,
        provider_created_at=value,
        provider_updated_at=value,
    )
    with app.app_context():
        email = build_review_email("reviews@example.com", "key", event)
    assert "Anonymous reviewer" in email.text
    assert "No review text" in email.text
    assert "Nov 15, 2026 10:00 UTC" in email.text
    assert "Version " not in email.text and "Language " not in email.text
    assert "None" not in (email.html or "")


def test_version_code_and_new_review_updated_date_fallback(app: Flask) -> None:
    event = _event(app_version_name=None, app_version_code="20401", provider_created_at=None)
    with app.app_context():
        message = build_review_email("reviews@example.com", "key", event)
    assert "Version 20401" in message.text
    assert "Review date: Nov 15, 2026 10:30 UTC" in message.text


class _HTMLContent(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.text: list[str] = []
        self.tags: list[str] = []

    def handle_data(self, data: str) -> None:
        self.text.append(data)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.tags.append(tag)


def test_untrusted_content_is_inert_in_slack_and_html(app: Flask) -> None:
    malicious = "<@U123> <!channel> & <https://evil.test|Click> *bold* <script>x</script>"
    event = _event(
        title=malicious,
        body=malicious,
        author_name=malicious,
        app_version_name=malicious,
        locale=malicious,
    )
    event.app.display_name = malicious
    with app.app_context():
        slack = build_slack_message("https://hooks.slack.com/example", event)
        email = build_review_email("reviews@example.com", "key", event)
    assert "<@" not in slack.text and "<!channel>" not in slack.text
    assert "&lt;https://evil.test|Click&gt;" in slack.text
    assert malicious in [_block_text(block) for block in _slack_blocks(slack)]
    parser = _HTMLContent()
    parser.feed(email.html or "")
    assert not {"script", "a", "img", "iframe"}.intersection(parser.tags)
    assert malicious in "".join(parser.text)
    assert malicious in email.text


def test_slack_literal_blocks_preserve_multiline_content() -> None:
    body = "First line\n\nSecond line 😀\n<@U123> <!channel> <https://example.com|literal> *plain*"
    slack = build_slack_message("https://hooks.slack.com/example", _event(body=body))
    assert body in [_block_text(block) for block in _slack_blocks(slack)]


@pytest.mark.parametrize("rating,color", [(1, "#dc2626"), (3, "#d97706"), (5, "#16a34a")])
def test_slack_card_has_rating_accent_and_clear_content_hierarchy(rating: int, color: str) -> None:
    message = build_slack_message("https://hooks.slack.com/example", _event(rating=rating))
    assert message.attachments[0]["color"] == color
    blocks = cast(list[dict[str, Any]], message.attachments[0]["blocks"])
    assert _block_text(blocks[0]) == "My App"
    assert blocks[0]["elements"][0]["elements"][0]["style"] == {"bold": True}
    assert f"{rating}/5 · Alex" in _block_text(blocks[1])
    assert _block_text(blocks[2]) == "A useful app"
    assert blocks[2]["elements"][0]["elements"][0]["style"] == {"bold": True}
    assert blocks[-1]["type"] == "context"


@pytest.mark.parametrize("body", ["x" * 10_000, "😀" * 5000, "<&>" * 3000])
def test_slack_limits_mark_excerpts_without_cutting_entities_or_emoji(
    app: Flask, body: str
) -> None:
    event = _event(body=body)
    original_payload = dict(event.payload)
    slack = build_slack_message("https://hooks.slack.com/example", event)
    assert len(slack.text.encode("utf-16-le")) <= 8000
    assert "[Excerpt — full review retained in ReviewCourier.]" in slack.text
    assert len(_slack_blocks(slack)) < 50
    for block in _slack_blocks(slack):
        value = _block_text(block)
        limit = 3000
        assert len(value.encode("utf-16-le")) <= limit * 2
        assert "\ufffd" not in value
    before_marker = slack.text.split("\n\n[Excerpt")[0]
    assert before_marker.rfind("&") <= before_marker.rfind(";")
    assert event.payload == original_payload
    with app.app_context():
        email = build_review_email("reviews@example.com", "key", event)
    assert body in email.text and html.escape(body) in (email.html or "")
    assert "[Excerpt" not in email.text


def test_test_notification_and_subject_header_safety(app: Flask) -> None:
    with app.app_context():
        test = build_review_email("reviews@example.com", "key", None)
        slack = build_slack_message("https://hooks.slack.com/example", None)
        event = _event()
        event.app.display_name = "App\r\nBcc:attacker@example.com " + "😀" * 255
        review = build_review_email("reviews@example.com", "key", event)
    assert "Test notification" in test.subject
    assert "no real review was used" in test.text and "no real review was used" in slack.text
    assert "\r" not in review.subject and "\n" not in review.subject
    assert len(review.subject) < 255
