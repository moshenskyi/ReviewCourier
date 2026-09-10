# pyright: reportUnknownMemberType=false, reportUnknownVariableType=false

from typing import Any, Protocol, cast

from authlib.integrations.flask_client import OAuth
from flask import Flask, Response
from requests import RequestException

from app.extensions import RedisStore
from app.providers.errors import TransientProviderError

GOOGLE_PLAY_SCOPE = "https://www.googleapis.com/auth/androidpublisher"
GOOGLE_OAUTH_SCOPES = f"openid email {GOOGLE_PLAY_SCOPE}"
_EXTENSION_KEY = "reviewcourier.google_oauth"


class GoogleOAuthGateway(Protocol):
    @property
    def is_configured(self) -> bool: ...

    def authorize_redirect(self, redirect_uri: str) -> Response: ...

    def fetch_token(self) -> dict[str, Any]: ...


class AuthlibGoogleOAuthGateway:
    def __init__(self, app: Flask) -> None:
        client_id = cast(str, app.config["GOOGLE_PLAY_CLIENT_ID"])
        client_secret = cast(str, app.config["GOOGLE_PLAY_CLIENT_SECRET"])
        self._configured = bool(client_id and client_secret)
        state_cache = app.extensions[RedisStore.extension_key]
        registry = OAuth(app, cache=state_cache)
        self._client = registry.register(
            "google_play",
            client_id=client_id,
            client_secret=client_secret,
            server_metadata_url="https://accounts.google.com/.well-known/openid-configuration",
            client_kwargs={
                "scope": GOOGLE_OAUTH_SCOPES,
                "code_challenge_method": "S256",
            },
        )
        self._client.framework.expires_in = 600

    @property
    def is_configured(self) -> bool:
        return self._configured

    def authorize_redirect(self, redirect_uri: str) -> Response:
        try:
            return cast(
                Response,
                self._client.authorize_redirect(
                    redirect_uri,
                    access_type="offline",
                    include_granted_scopes="true",
                    prompt="consent",
                ),
            )
        except RequestException as error:
            raise TransientProviderError(
                "Google authorization is temporarily unavailable."
            ) from error

    def fetch_token(self) -> dict[str, Any]:
        try:
            return cast(dict[str, Any], self._client.authorize_access_token())
        except RequestException as error:
            raise TransientProviderError(
                "Google authorization is temporarily unavailable."
            ) from error


def init_google_oauth(app: Flask) -> None:
    app.extensions[_EXTENSION_KEY] = AuthlibGoogleOAuthGateway(app)


def get_google_oauth(app: Flask) -> GoogleOAuthGateway:
    return cast(GoogleOAuthGateway, app.extensions[_EXTENSION_KEY])


def set_google_oauth(app: Flask, gateway: GoogleOAuthGateway) -> None:
    app.extensions[_EXTENSION_KEY] = gateway
