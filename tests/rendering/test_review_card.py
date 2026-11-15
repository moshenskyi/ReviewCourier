import pytest
from flask import Flask
from playwright.sync_api import Error as PlaywrightError
from pytest import MonkeyPatch
from redis.exceptions import ConnectionError as RedisConnectionError

from app.rendering.domain import CardFallbackReason, ReviewCardData
from app.rendering.png import valid_card_png
from app.rendering.review_card import PlaywrightReviewCardRenderer, ReviewCardRenderError


def test_review_card_template_escapes_untrusted_content(app: Flask) -> None:
    card = ReviewCardData(
        app_name="Example <App>",
        title="<script>alert(1)</script>",
        body="Helpful & fast",
        rating=5,
        author_name="<Reviewer>",
        app_version_name="2.4.1",
        locale="en-US",
        review_date="September 11, 2026",
        is_test=True,
    )

    with app.app_context():
        rendered = app.jinja_env.get_template("rendering/review_card.html").render(
            card=card,
            inline_styles=True,
            stylesheet="body { color: white; }",
        )

    assert "<script>" not in rendered
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in rendered
    assert "Example &lt;App&gt;" in rendered
    assert "Helpful &amp; fast" in rendered
    assert "TEST PREVIEW" in rendered


def test_review_card_data_rejects_unbounded_content() -> None:
    with pytest.raises(ValueError, match="body exceeds"):
        ReviewCardData(
            app_name="Example App",
            title="Useful",
            body="x" * 10_001,
            rating=5,
            author_name="Reviewer",
            app_version_name=None,
            locale=None,
            review_date="Sep 27, 2026",
        )


def test_renderer_capacity_failure_is_safe_before_browser_launch(app: Flask) -> None:
    class BusyLock:
        def acquire(self, *, blocking: bool = True, blocking_timeout: float | None = None) -> bool:
            assert blocking
            assert blocking_timeout == 3.0
            return False

        def release(self) -> None:
            pytest.fail("An unacquired render lock must not be released.")

    class BusyLockStore:
        def lock(
            self,
            name: str,
            timeout: float | None = None,
            *,
            thread_local: bool = True,
        ) -> BusyLock:
            assert name == "reviewcourier:review-card-render"
            assert timeout == 60.0
            assert thread_local is False
            return BusyLock()

    card = ReviewCardData(
        app_name="Example App",
        title="Useful",
        body="Fast and reliable.",
        rating=5,
        author_name="Reviewer",
        app_version_name=None,
        locale=None,
        review_date="Sep 27, 2026",
    )

    with pytest.raises(ReviewCardRenderError, match="at capacity"):
        PlaywrightReviewCardRenderer(app, BusyLockStore()).render_png(card)


@pytest.mark.parametrize("failure", ["redis_create", "redis_acquire", "browser", "invalid_png"])
def test_renderer_failures_are_sanitized_and_release_acquired_locks(
    app: Flask, monkeypatch: MonkeyPatch, failure: str
) -> None:
    released: list[bool] = []

    class Lock:
        def acquire(self, *, blocking: bool = True, blocking_timeout: float | None = None) -> bool:
            if failure == "redis_acquire":
                raise RedisConnectionError("private Redis address")
            return True

        def release(self) -> None:
            released.append(True)

    class LockStore:
        def lock(
            self, name: str, timeout: float | None = None, *, thread_local: bool = True
        ) -> Lock:
            if failure == "redis_create":
                raise RedisConnectionError("private Redis address")
            return Lock()

    def render(self: PlaywrightReviewCardRenderer, card: ReviewCardData) -> bytes:
        if failure == "browser":
            raise PlaywrightError("private browser error")
        return b"\x89PNG\r\n\x1a\ntruncated"

    monkeypatch.setattr(PlaywrightReviewCardRenderer, "_render_with_browser", render)
    card = ReviewCardData("App", "Title", "Body", 5, "Author", None, None, "Nov 15, 2026")
    with pytest.raises(ReviewCardRenderError) as caught:
        PlaywrightReviewCardRenderer(app, LockStore()).render_png(card)
    assert "private" not in str(caught.value)
    expected = {
        "redis_create": CardFallbackReason.RENDERER_UNAVAILABLE,
        "redis_acquire": CardFallbackReason.RENDERER_UNAVAILABLE,
        "browser": CardFallbackReason.RENDER_FAILED,
        "invalid_png": CardFallbackReason.INVALID_IMAGE,
    }
    assert caught.value.reason == expected[failure]
    assert released == ([] if failure.startswith("redis") else [True])


def test_png_validation_rejects_truncation_corruption_and_unbounded_images(card_png: bytes) -> None:
    assert valid_card_png(card_png)
    assert not valid_card_png(card_png[:24])
    assert not valid_card_png(card_png[:-1])
    assert not valid_card_png(card_png + b"extra")
    assert not valid_card_png(card_png[:50] + b"corrupt" + card_png[57:])
    assert not valid_card_png(b"\x89PNG\r\n\x1a\n" + b"x" * (10 * 1024 * 1024))


def test_edited_card_template_shows_label_date_and_missing_metadata(app: Flask) -> None:
    card = ReviewCardData(
        "App", "", "نص التقييم 🚀", 3, "محمد", None, None, "Nov 15, 2026", is_edited=True
    )
    rendered = app.jinja_env.get_template("rendering/review_card.html").render(
        card=card, inline_styles=True, stylesheet=""
    )
    assert "Edited review" in rendered
    assert "Nov 15, 2026 · UTC" in rendered
    assert "نص التقييم 🚀" in rendered
    assert 'dir="auto"' in rendered
    assert "Version" not in rendered and "None" not in rendered
