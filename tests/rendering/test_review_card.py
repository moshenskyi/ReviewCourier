import pytest
from flask import Flask

from app.rendering.domain import ReviewCardData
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
            body="x" * 421,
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
