import httpx
import pytest

from app.providers.errors import ConnectionNeedsAttentionError, ProviderRateLimitedError
from app.providers.google_play.client import GooglePlayReviewsClient


def test_reviews_client_uses_bearer_token_and_token_pagination() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["Authorization"] == "Bearer access-secret"
        assert request.url.params["token"] == "next-page"
        assert request.url.params["maxResults"] == "25"
        return httpx.Response(
            200,
            json={"reviews": [], "tokenPagination": {"nextPageToken": "after"}},
        )

    http_client = httpx.Client(
        base_url="https://androidpublisher.googleapis.com",
        transport=httpx.MockTransport(handler),
    )
    client = GooglePlayReviewsClient(http_client)

    page = client.list_reviews(
        "access-secret", "com.example.app", page_token="next-page", max_results=25
    )

    assert page.token_pagination is not None
    assert page.token_pagination.next_page_token == "after"


@pytest.mark.parametrize(
    ("status", "error_type"),
    [(403, ConnectionNeedsAttentionError), (429, ProviderRateLimitedError)],
)
def test_reviews_client_maps_provider_failures_to_stable_errors(
    status: int, error_type: type[Exception]
) -> None:
    transport = httpx.MockTransport(
        lambda _request: httpx.Response(status, json={"error": {"message": "raw secret detail"}})
    )
    http_client = httpx.Client(
        base_url="https://androidpublisher.googleapis.com", transport=transport
    )

    with pytest.raises(error_type) as caught:
        GooglePlayReviewsClient(http_client).verify_package_access("secret", "com.example.app")

    assert "raw secret detail" not in str(caught.value)
