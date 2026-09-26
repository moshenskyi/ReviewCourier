# pyright: reportUnknownMemberType=false, reportUnknownVariableType=false

from typing import Any, Protocol, cast

from authlib.integrations.flask_client import OAuth
from flask import Flask, Response
from requests import RequestException

from app.destinations.errors import TransientDestinationError
from app.extensions import RedisStore

SLACK_OAUTH_SCOPE = "incoming-webhook"
_EXTENSION_KEY = "reviewcourier.slack_oauth"


class SlackOAuthGateway(Protocol):
    @property
    def is_configured(self) -> bool: ...

    def authorize_redirect(self, redirect_uri: str) -> Response: ...

    def fetch_token(self, redirect_uri: str) -> dict[str, Any]: ...


class AuthlibSlackOAuthGateway:
    def __init__(self, app: Flask) -> None:
        client_id = cast(str, app.config["SLACK_CLIENT_ID"])
        client_secret = cast(str, app.config["SLACK_CLIENT_SECRET"])
        self._configured = bool(client_id and client_secret)
        registry = OAuth(app, cache=app.extensions[RedisStore.extension_key])
        self._client = registry.register(
            "slack",
            client_id=client_id,
            client_secret=client_secret,
            authorize_url="https://slack.com/oauth/v2/authorize",
            access_token_url="https://slack.com/api/oauth.v2.access",
            client_kwargs={"scope": SLACK_OAUTH_SCOPE},
        )
        self._client.framework.expires_in = 600

    @property
    def is_configured(self) -> bool:
        return self._configured

    def authorize_redirect(self, redirect_uri: str) -> Response:
        try:
            return cast(Response, self._client.authorize_redirect(redirect_uri))
        except RequestException as error:
            raise TransientDestinationError(
                "Slack authorization is temporarily unavailable.", code="slack_oauth_unavailable"
            ) from error

    def fetch_token(self, redirect_uri: str) -> dict[str, Any]:
        try:
            return cast(
                dict[str, Any], self._client.authorize_access_token(redirect_uri=redirect_uri)
            )
        except RequestException as error:
            raise TransientDestinationError(
                "Slack authorization is temporarily unavailable.", code="slack_oauth_unavailable"
            ) from error


def init_slack_oauth(app: Flask) -> None:
    app.extensions[_EXTENSION_KEY] = AuthlibSlackOAuthGateway(app)


def get_slack_oauth(app: Flask) -> SlackOAuthGateway:
    return cast(SlackOAuthGateway, app.extensions[_EXTENSION_KEY])


def set_slack_oauth(app: Flask, gateway: SlackOAuthGateway) -> None:
    app.extensions[_EXTENSION_KEY] = gateway
