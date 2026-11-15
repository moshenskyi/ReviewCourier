from dataclasses import dataclass
from enum import StrEnum

_MAX_APP_NAME = 255
_MAX_TITLE = 10_000
_MAX_BODY = 10_000
_MAX_AUTHOR_NAME = 500
_MAX_METADATA = 255
_MAX_DATE = 40


class CardFallbackReason(StrEnum):
    RENDERER_BUSY = "renderer_busy"
    RENDERER_UNAVAILABLE = "renderer_unavailable"
    RENDER_FAILED = "render_failed"
    CONTENT_TOO_LARGE = "content_too_large"
    INVALID_IMAGE = "invalid_image"
    IMAGE_REJECTED = "image_rejected"


@dataclass(frozen=True, slots=True)
class ReviewCardData:
    app_name: str
    title: str
    body: str
    rating: int
    author_name: str
    app_version_name: str | None
    locale: str | None
    review_date: str
    is_test: bool = False
    is_edited: bool = False

    def __post_init__(self) -> None:
        if not 1 <= self.rating <= 5:
            raise ValueError("Review-card rating must be between 1 and 5.")
        limits = (
            ("app_name", self.app_name, _MAX_APP_NAME),
            ("title", self.title, _MAX_TITLE),
            ("body", self.body, _MAX_BODY),
            ("author_name", self.author_name, _MAX_AUTHOR_NAME),
            ("app_version_name", self.app_version_name, _MAX_METADATA),
            ("locale", self.locale, _MAX_METADATA),
            ("review_date", self.review_date, _MAX_DATE),
        )
        for field_name, value, maximum in limits:
            if value is not None and len(value) > maximum:
                raise ValueError(f"Review-card {field_name} exceeds {maximum} characters.")
