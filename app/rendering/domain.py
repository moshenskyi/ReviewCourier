from dataclasses import dataclass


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
