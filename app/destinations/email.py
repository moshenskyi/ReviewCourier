from typing import cast

import httpx
from flask import Flask

from app.destinations.domain import DeliveryResult, EmailMessage
from app.destinations.errors import (
    DestinationRateLimitedError,
    PermanentDestinationError,
    TransientDestinationError,
)

_EXTENSION_KEY = "reviewcourier.email_client"


class EmailClient:
    def __init__(self, api_key: str, sender: str, http: httpx.Client | None = None) -> None:
        self._api_key = api_key
        self._sender = sender
        self._http = http

    def send(self, message: EmailMessage) -> DeliveryResult:
        if not self._api_key:
            raise PermanentDestinationError(
                "Email delivery is not configured.", code="email_not_configured"
            )
        payload = {
            "from": self._sender,
            "to": [message.email],
            "subject": message.subject,
            "text": message.text,
        }
        if message.html is not None:
            payload["html"] = message.html
        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Idempotency-Key": message.idempotency_key,
        }
        try:
            if self._http is None:
                with httpx.Client(
                    timeout=httpx.Timeout(10.0, connect=3.0),
                    follow_redirects=False,
                    trust_env=False,
                ) as client:
                    response = client.post(
                        "https://api.resend.com/emails", json=payload, headers=headers
                    )
            else:
                response = self._http.post(
                    "https://api.resend.com/emails", json=payload, headers=headers
                )
        except httpx.HTTPError:
            raise TransientDestinationError(
                "Email provider is temporarily unavailable.", code="email_unavailable"
            ) from None
        if response.status_code == 429:
            raise DestinationRateLimitedError("Email provider rate limited this message.")
        if response.status_code >= 500 or response.status_code == 408:
            raise TransientDestinationError(
                "Email provider is temporarily unavailable.", code="email_unavailable"
            )
        try:
            decoded = cast(object, response.json())
        except ValueError:
            raise PermanentDestinationError(
                "Email provider returned an invalid response."
            ) from None
        if not isinstance(decoded, dict):
            raise PermanentDestinationError("Email provider returned an invalid response.")
        data = cast(dict[str, object], decoded)
        if response.status_code == 409 and data.get("name") == "concurrent_idempotent_requests":
            raise TransientDestinationError("Email request is still being processed.")
        message_id = data.get("id")
        if (
            not 200 <= response.status_code < 300
            or not isinstance(message_id, str)
            or not message_id
        ):
            raise PermanentDestinationError(
                "Email provider rejected this message.", code="email_rejected"
            )
        return DeliveryResult(provider_message_id=message_id[:255])


def get_email_client(app: Flask) -> EmailClient:
    configured = cast(dict[str, object], app.extensions).get(_EXTENSION_KEY)
    if configured is not None:
        return cast(EmailClient, configured)
    return EmailClient(
        api_key=cast(str, app.config["RESEND_API_KEY"] or ""),
        sender=cast(str, app.config["MAIL_FROM"]),
    )


def set_email_client(app: Flask, client: EmailClient) -> None:
    app.extensions[_EXTENSION_KEY] = client
