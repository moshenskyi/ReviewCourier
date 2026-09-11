from pathlib import Path
from typing import Protocol, cast

from flask import Flask
from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import sync_playwright

from app.rendering.domain import ReviewCardData

_RENDERER_KEY = "reviewcourier.review_card_renderer"
_CARD_WIDTH = 1200
_CARD_HEIGHT = 630


class ReviewCardRenderError(RuntimeError):
    """Raised when a review card cannot be rendered safely."""


class ReviewCardRenderer(Protocol):
    def render_png(self, card: ReviewCardData) -> bytes: ...


class PlaywrightReviewCardRenderer:
    def __init__(self, app: Flask) -> None:
        self._app = app

    def render_png(self, card: ReviewCardData) -> bytes:
        static_folder = cast(str, self._app.static_folder)
        stylesheet = Path(static_folder, "css", "review_card.css").read_text(encoding="utf-8")
        html = self._app.jinja_env.get_template("rendering/review_card.html").render(
            card=card,
            inline_styles=True,
            stylesheet=stylesheet,
        )
        try:
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(headless=True)
                try:
                    page = browser.new_page(
                        viewport={"width": _CARD_WIDTH, "height": _CARD_HEIGHT},
                        device_scale_factor=1,
                    )
                    page.set_content(html, wait_until="load")
                    image = page.screenshot(type="png")
                finally:
                    browser.close()
        except PlaywrightError as error:
            raise ReviewCardRenderError("Review card rendering failed.") from error
        if not image.startswith(b"\x89PNG\r\n\x1a\n"):
            raise ReviewCardRenderError("Review card renderer returned an invalid image.")
        return image


def get_review_card_renderer(app: Flask) -> ReviewCardRenderer:
    configured = app.extensions.get(_RENDERER_KEY)
    if configured is not None:
        return cast(ReviewCardRenderer, configured)
    return PlaywrightReviewCardRenderer(app)


def set_review_card_renderer(app: Flask, renderer: ReviewCardRenderer) -> None:
    app.extensions[_RENDERER_KEY] = renderer
