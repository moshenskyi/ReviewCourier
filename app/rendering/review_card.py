from pathlib import Path
from typing import Protocol, cast

from flask import Flask
from jinja2 import TemplateError
from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import sync_playwright
from redis.exceptions import LockError, RedisError

from app.extensions import RedisStore
from app.rendering.domain import ReviewCardData

_RENDERER_KEY = "reviewcourier.review_card_renderer"
_CARD_WIDTH = 1200
_CARD_HEIGHT = 630
_MAX_PNG_BYTES = 10 * 1024 * 1024
_RENDER_LOCK_KEY = "reviewcourier:review-card-render"


class ReviewCardRenderError(RuntimeError):
    """Raised when a review card cannot be rendered safely."""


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
        lock = self._lock_store.lock(
            _RENDER_LOCK_KEY,
            timeout=float(cast(int, self._app.config["REVIEW_CARD_RENDER_LOCK_SECONDS"])),
            thread_local=False,
        )
        try:
            acquired = lock.acquire(
                blocking=True,
                blocking_timeout=float(
                    cast(int, self._app.config["REVIEW_CARD_RENDER_WAIT_SECONDS"])
                ),
            )
            if not acquired:
                raise ReviewCardRenderError("Review-card renderer is at capacity.")
            try:
                image = self._render_with_browser(card)
            finally:
                lock.release()
        except ReviewCardRenderError:
            raise
        except (LockError, OSError, PlaywrightError, RedisError, TemplateError) as error:
            raise ReviewCardRenderError("Review card rendering failed.") from error
        if not image.startswith(b"\x89PNG\r\n\x1a\n") or len(image) > _MAX_PNG_BYTES:
            raise ReviewCardRenderError("Review card renderer returned an invalid image.")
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
                    viewport={"width": _CARD_WIDTH, "height": _CARD_HEIGHT},
                    device_scale_factor=1,
                    java_script_enabled=False,
                )
                page.set_default_timeout(10_000)
                page.set_content(html, wait_until="load", timeout=10_000)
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
