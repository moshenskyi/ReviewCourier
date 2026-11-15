from math import ceil
from pathlib import Path
from typing import Protocol, cast

from flask import Flask
from jinja2 import TemplateError
from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import sync_playwright
from redis.exceptions import LockError, RedisError

from app.extensions import RedisStore
from app.rendering.domain import CardFallbackReason, ReviewCardData
from app.rendering.png import CARD_WIDTH, MAX_CARD_HEIGHT, valid_card_png

_RENDERER_KEY = "reviewcourier.review_card_renderer"
_RENDER_LOCK_KEY = "reviewcourier:review-card-render"


class ReviewCardRenderError(RuntimeError):
    """Raised when a review card cannot be rendered safely."""

    def __init__(
        self, message: str, *, reason: CardFallbackReason = CardFallbackReason.RENDER_FAILED
    ) -> None:
        super().__init__(message)
        self.reason = reason


class ReviewCardRenderer(Protocol):
    def render_png(self, card: ReviewCardData) -> bytes: ...


class RenderLock(Protocol):
    def acquire(self, *, blocking: bool = True, blocking_timeout: float | None = None) -> bool: ...

    def release(self) -> None: ...


class RenderLockStore(Protocol):
    def lock(
        self,
        name: str,
        timeout: float | None = None,
        *,
        thread_local: bool = True,
    ) -> RenderLock: ...


class PlaywrightReviewCardRenderer:
    def __init__(self, app: Flask, lock_store: RenderLockStore | None = None) -> None:
        self._app = app
        self._lock_store = lock_store or cast(
            RenderLockStore, app.extensions[RedisStore.extension_key]
        )

    def render_png(self, card: ReviewCardData) -> bytes:
        try:
            lock = self._lock_store.lock(
                _RENDER_LOCK_KEY,
                timeout=float(cast(int, self._app.config["REVIEW_CARD_RENDER_LOCK_SECONDS"])),
                thread_local=False,
            )
            acquired = lock.acquire(
                blocking=True,
                blocking_timeout=float(
                    cast(int, self._app.config["REVIEW_CARD_RENDER_WAIT_SECONDS"])
                ),
            )
            if not acquired:
                raise ReviewCardRenderError(
                    "Review-card renderer is at capacity.", reason=CardFallbackReason.RENDERER_BUSY
                )
            try:
                image = self._render_with_browser(card)
            finally:
                lock.release()
        except ReviewCardRenderError:
            raise
        except (LockError, RedisError) as error:
            raise ReviewCardRenderError(
                "Review-card renderer is unavailable.",
                reason=CardFallbackReason.RENDERER_UNAVAILABLE,
            ) from error
        except (OSError, PlaywrightError, TemplateError) as error:
            raise ReviewCardRenderError("Review card rendering failed.") from error
        if not valid_card_png(image):
            raise ReviewCardRenderError(
                "Review card renderer returned an invalid image.",
                reason=CardFallbackReason.INVALID_IMAGE,
            )
        return image

    def _render_with_browser(self, card: ReviewCardData) -> bytes:
        static_folder = cast(str, self._app.static_folder)
        stylesheet = Path(static_folder, "css", "review_card.css").read_text(encoding="utf-8")
        html = self._app.jinja_env.get_template("rendering/review_card.html").render(
            card=card,
            inline_styles=True,
            stylesheet=stylesheet,
        )
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True, timeout=10_000)
            try:
                page = browser.new_page(
                    viewport={"width": CARD_WIDTH, "height": 630},
                    device_scale_factor=1,
                    java_script_enabled=False,
                    service_workers="block",
                )
                page.route("**/*", lambda route: route.abort())
                page.set_default_timeout(10_000)
                page.set_content(html, wait_until="load", timeout=10_000)
                bounds = page.locator("body").bounding_box()
                if bounds is None or bounds["height"] > MAX_CARD_HEIGHT:
                    raise ReviewCardRenderError(
                        "Review content exceeds card dimensions.",
                        reason=CardFallbackReason.CONTENT_TOO_LARGE,
                    )
                page.set_viewport_size({"width": CARD_WIDTH, "height": ceil(bounds["height"])})
                return page.screenshot(type="png", animations="disabled", caret="hide")
            finally:
                browser.close()


def get_review_card_renderer(app: Flask) -> ReviewCardRenderer:
    configured = app.extensions.get(_RENDERER_KEY)
    if configured is not None:
        return cast(ReviewCardRenderer, configured)
    return PlaywrightReviewCardRenderer(app)


def set_review_card_renderer(app: Flask, renderer: ReviewCardRenderer) -> None:
    app.extensions[_RENDERER_KEY] = renderer
