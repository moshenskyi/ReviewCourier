from typing import cast

import httpx
from flask import Flask

from app.destinations.domain import DeliveryResult, SlackMessage
from app.destinations.errors import (
    DestinationNeedsAttentionError,
    DestinationRateLimitedError,
    PermanentDestinationError,
    TransientDestinationError,
)

_EXTENSION_KEY = "reviewcourier.slack_client"


class SlackClient:
    def __init__(self, http: httpx.Client | None = None) -> None:
        self._http = http

    def send(self, message: SlackMessage) -> DeliveryResult:
        payload = {
            "text": message.text,
            "blocks": message.blocks,
            "attachments": message.attachments,
            "mrkdwn": False,
            "parse": "none",
            "unfurl_links": False,
            "unfurl_media": False,
        }
        try:
            if self._http is None:
                with httpx.Client(timeout=httpx.Timeout(10.0, connect=3.0)) as client:
                    response = client.post(message.webhook_url, json=payload)
            else:
                response = self._http.post(message.webhook_url, json=payload)
        except httpx.TransportError as error:
            raise TransientDestinationError(
                "Slack is temporarily unavailable.", code="slack_unavailable"
            ) from error
        if response.status_code == 429:
            retry_after = response.headers.get("Retry-After", "")
            seconds = int(retry_after) if retry_after.isdigit() else None
            raise DestinationRateLimitedError(
                "Slack rate limited this message.",
                retry_after_seconds=seconds,
            )
        if response.status_code >= 500:
            raise TransientDestinationError(
                "Slack is temporarily unavailable.", code="slack_unavailable"
            )
        if response.status_code in {403, 404, 410}:
            raise DestinationNeedsAttentionError(
                "Slack rejected this webhook.", code="slack_webhook_invalid"
            )
        if response.status_code != 200 or response.text.strip() != "ok":
            raise PermanentDestinationError("Slack rejected this message.", code="slack_rejected")
        return DeliveryResult(provider_message_id="accepted")


def get_slack_client(app: Flask) -> SlackClient:
    configured = app.extensions.get(_EXTENSION_KEY)
    if configured is not None:
        return cast(SlackClient, configured)
    return SlackClient()


def set_slack_client(app: Flask, client: SlackClient) -> None:
    app.extensions[_EXTENSION_KEY] = client
