from collections.abc import Mapping
from time import time
from typing import Any, cast
from urllib.parse import quote

import httpx
from flask import Flask
from pydantic import ValidationError

from app.providers.errors import (
    ConnectionNeedsAttentionError,
    PermanentProviderError,
    ProviderRateLimitedError,
    TransientProviderError,
)
from app.providers.google_play.schemas import (
    GoogleReview,
    OAuthCredential,
    ReplyResponse,
    ReviewsListResponse,
)

_REVIEWS_CLIENT_KEY = "reviewcourier.google_play_reviews_client"
_TOKEN_CLIENT_KEY = "reviewcourier.google_oauth_token_client"


class GooglePlayReviewsClient:
    def __init__(self, client: httpx.Client | None = None) -> None:
        self._client = client

    def list_reviews(
        self,
        access_token: str,
        package_name: str,
        *,
        page_token: str | None = None,
        max_results: int = 100,
    ) -> ReviewsListResponse:
        if not 1 <= max_results <= 100:
            raise ValueError("max_results must be between 1 and 100")
        params: dict[str, str | int] = {"maxResults": max_results}
        if page_token:
            params["token"] = page_token
        headers = {"Authorization": f"Bearer {access_token}"}
        encoded_package = quote(package_name, safe=".")
        path = f"/androidpublisher/v3/applications/{encoded_package}/reviews"
        response = self._request("GET", path, headers=headers, params=params)
        return self._parse_response(response)

    def get_review(self, access_token: str, package_name: str, review_id: str) -> GoogleReview:
        response = self._request(
            "GET",
            self._review_path(package_name, review_id),
            headers={"Authorization": f"Bearer {access_token}"},
        )
        try:
            return GoogleReview.model_validate(self._response_payload(response))
        except ValidationError as error:
            raise PermanentProviderError("Google Play returned an invalid response.") from error

    def reply_to_review(
        self, access_token: str, package_name: str, review_id: str, reply_text: str
    ) -> ReplyResponse:
        try:
            response = self._request(
                "POST",
                self._review_path(package_name, review_id) + ":reply",
                headers={"Authorization": f"Bearer {access_token}"},
                json={"replyText": reply_text},
            )
            return ReplyResponse.model_validate(self._response_payload(response))
        except (TransientProviderError, PermanentProviderError, ValidationError) as error:
            # A failed response does not prove that a write was rejected.
            raise PermanentProviderError(
                "Reply outcome is unknown. Read the review before considering another write.",
                code="reply_outcome_unknown",
            ) from error

    @staticmethod
    def _review_path(package_name: str, review_id: str) -> str:
        return (
            f"/androidpublisher/v3/applications/{quote(package_name, safe='.')}/reviews/"
            f"{quote(review_id, safe='')}"
        )

    def _request(
        self,
        method: str,
        path: str,
        *,
        headers: dict[str, str],
        params: dict[str, str | int] | None = None,
        json: dict[str, str] | None = None,
    ) -> httpx.Response:
        try:
            if self._client is not None:
                return self._client.request(method, path, headers=headers, params=params, json=json)
            with httpx.Client(
                base_url="https://androidpublisher.googleapis.com",
                timeout=httpx.Timeout(15.0, connect=3.0),
            ) as client:
                return client.request(method, path, headers=headers, params=params, json=json)
        except httpx.HTTPError as error:
            raise TransientProviderError("Google Play is temporarily unreachable.") from error

    def verify_package_access(self, access_token: str, package_name: str) -> None:
        self.list_reviews(access_token, package_name, max_results=1)

    @staticmethod
    def _parse_response(response: httpx.Response) -> ReviewsListResponse:
        try:
            return ReviewsListResponse.model_validate(
                GooglePlayReviewsClient._response_payload(response)
            )
        except ValidationError as error:
            raise PermanentProviderError("Google Play returned an invalid response.") from error

    @staticmethod
    def _response_payload(response: httpx.Response) -> Mapping[str, Any]:
        if response.status_code == 401:
            raise ConnectionNeedsAttentionError(
                "Reconnect Google Play to continue.", code="oauth_invalid"
            )
        if response.status_code in {403, 404}:
            raise ConnectionNeedsAttentionError(
                "Google Play could not access that package. "
                "Check the package name and account permissions.",
                code="package_access_denied",
            )
        if response.status_code == 429:
            raise ProviderRateLimitedError(
                "Google Play rate-limited this request. Try again shortly.",
                code="google_play_rate_limited",
            )
        if response.status_code >= 500:
            raise TransientProviderError(
                "Google Play is temporarily unavailable.", code="google_play_unavailable"
            )
        if response.is_error:
            raise PermanentProviderError("Google Play rejected the request.")
        try:
            payload = cast(Mapping[str, Any], response.json())
            return payload
        except (ValueError, ValidationError) as error:
            raise PermanentProviderError("Google Play returned an invalid response.") from error


class GoogleOAuthTokenClient:
    def __init__(
        self,
        client_id: str,
        client_secret: str,
        client: httpx.Client | None = None,
    ) -> None:
        self._client_id = client_id
        self._client_secret = client_secret
        self._client = client

    def refresh(self, refresh_token: str) -> OAuthCredential:
        data = {
            "client_id": self._client_id,
            "client_secret": self._client_secret,
            "refresh_token": refresh_token,
            "grant_type": "refresh_token",
        }
        if self._client is not None:
            response = self._client.post("/token", data=data)
            return self._parse_token_response(response)
        try:
            with httpx.Client(
                base_url="https://oauth2.googleapis.com",
                timeout=httpx.Timeout(10.0, connect=3.0),
            ) as client:
                response = client.post("/token", data=data)
                return self._parse_token_response(response)
        except (httpx.TimeoutException, httpx.NetworkError) as error:
            raise TransientProviderError(
                "Google authorization is temporarily unavailable."
            ) from error

    def revoke(self, token: str) -> None:
        try:
            with httpx.Client(timeout=httpx.Timeout(10.0, connect=3.0)) as client:
                client.post("https://oauth2.googleapis.com/revoke", data={"token": token})
        except httpx.HTTPError:
            return

    @staticmethod
    def _parse_token_response(response: httpx.Response) -> OAuthCredential:
        if response.status_code in {400, 401}:
            raise ConnectionNeedsAttentionError("Reconnect Google Play to continue.")
        if response.status_code == 429:
            raise ProviderRateLimitedError("Google authorization is temporarily rate-limited.")
        if response.status_code >= 500:
            raise TransientProviderError("Google authorization is temporarily unavailable.")
        if response.is_error:
            raise PermanentProviderError("Google authorization rejected the request.")
        try:
            payload = cast(dict[str, Any], response.json())
            if "expires_at" not in payload and isinstance(payload.get("expires_in"), (int, float)):
                payload["expires_at"] = time() + float(payload["expires_in"])
            return OAuthCredential.model_validate(payload)
        except (ValueError, ValidationError) as error:
            raise PermanentProviderError(
                "Google authorization returned an invalid response."
            ) from error


def get_reviews_client(app: Flask) -> GooglePlayReviewsClient:
    configured = app.extensions.get(_REVIEWS_CLIENT_KEY)
    if configured is not None:
        return cast(GooglePlayReviewsClient, configured)
    return GooglePlayReviewsClient()


def get_token_client(app: Flask) -> GoogleOAuthTokenClient:
    configured = app.extensions.get(_TOKEN_CLIENT_KEY)
    if configured is not None:
        return cast(GoogleOAuthTokenClient, configured)
    return GoogleOAuthTokenClient(
        client_id=cast(str, app.config["GOOGLE_PLAY_CLIENT_ID"]),
        client_secret=cast(str, app.config["GOOGLE_PLAY_CLIENT_SECRET"]),
    )


def set_reviews_client(app: Flask, client: GooglePlayReviewsClient) -> None:
    app.extensions[_REVIEWS_CLIENT_KEY] = client


def set_token_client(app: Flask, client: GoogleOAuthTokenClient) -> None:
    app.extensions[_TOKEN_CLIENT_KEY] = client
