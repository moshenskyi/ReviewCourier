from datetime import UTC, datetime
from uuid import uuid4

from app.providers.google_play.mapper import map_review
from app.providers.google_play.schemas import GoogleReview


def test_google_review_is_normalized_without_leaking_provider_shape() -> None:
    provider_review = GoogleReview.model_validate(
        {
            "reviewId": "review-123",
            "authorName": "Ada",
            "comments": [
                {
                    "userComment": {
                        "text": "Old text",
                        "starRating": 3,
                        "lastModified": {"seconds": "1700000000", "nanos": 0},
                    }
                },
                {
                    "userComment": {
                        "text": "Excellent\tWorks perfectly now.",
                        "starRating": 5,
                        "reviewerLanguage": "en",
                        "appVersionCode": 42,
                        "appVersionName": "2.4.1",
                        "device": "fallback-device",
                        "deviceMetadata": {"productName": "Pixel 9"},
                        "lastModified": {"seconds": "1700000100", "nanos": 500000000},
                    }
                },
            ],
        }
    )
    app_id = uuid4()

    review = map_review(provider_review, app_id)

    assert review.external_id == "review-123"
    assert review.app_id == app_id
    assert review.title == "Excellent"
    assert review.body == "Works perfectly now."
    assert review.rating == 5
    assert review.device == "Pixel 9"
    assert review.app_version_code == "42"
    assert review.country is None
    assert review.provider_created_at == datetime.fromtimestamp(1700000000, tz=UTC)
    assert review.provider_updated_at == datetime.fromtimestamp(1700000100.5, tz=UTC)
