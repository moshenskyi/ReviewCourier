from collections.abc import Mapping
from typing import Any, cast
from urllib.parse import quote

import httpx
from flask import Flask
from pydantic import ValidationError

from app.destinations.domain import DeliveryResult
from app.destinations.errors import (
    DestinationImageRejectedError,
    DestinationNeedsAttentionError,
    DestinationRateLimitedError,
    PermanentDestinationError,
    TransientDestinationError,
)
from app.destinations.schemas import (
    TelegramBooleanResponse,
    TelegramErrorResponse,
    TelegramSendResponse,
)
from app.rendering.png import valid_card_png

_CLIENT_KEY = "reviewcourier.telegram_client"
_PHOTO_REJECTIONS = {
    "PHOTO_INVALID_DIMENSIONS",
    "PHOTO_INVALID",
    "PHOTO_EXT_INVALID",
    "PHOTO_CONTENT_TYPE_INVALID",
    "PHOTO_SAVE_FILE_INVALID",
    "IMAGE_PROCESS_FAILED",
    "FILE_TOO_BIG",
    "REQUEST ENTITY TOO LARGE",
}


class TelegramClient:
    def __init__(self, bot_token: str, client: httpx.Client | None = None) -> None:
        self._bot_token = bot_token
        self._client = client

    def send_message(self, chat_id: str, text: str) -> DeliveryResult:
        payload: dict[str, object] = {
            "chat_id": chat_id,
            "text": text,
            "link_preview_options": {"is_disabled": True},
        }
        if self._client is not None:
            response = self._client.post("/sendMessage", json=payload)
            return self._parse_response(response)
        try:
            token = quote(self._bot_token, safe=":")
            with httpx.Client(
                base_url=f"https://api.telegram.org/bot{token}",
                timeout=httpx.Timeout(10.0, connect=3.0),
            ) as client:
                response = client.post("/sendMessage", json=payload)
                return self._parse_response(response)
        except (httpx.TimeoutException, httpx.NetworkError) as error:
            raise TransientDestinationError(
                "Telegram is temporarily unreachable.", code="telegram_unreachable"
            ) from error

    def send_photo(self, chat_id: str, photo: bytes) -> DeliveryResult:
        if not valid_card_png(photo):
            raise DestinationImageRejectedError(
                "The generated review card is invalid.", code="telegram_invalid_photo"
            )
        data = {"chat_id": chat_id, "caption": ""}
        files = {"photo": ("reviewcourier-review.png", photo, "image/png")}
        try:
            if self._client is not None:
                response = self._client.post("/sendPhoto", data=data, files=files)
                return self._parse_photo_response(response)
            token = quote(self._bot_token, safe=":")
            with httpx.Client(
                base_url=f"https://api.telegram.org/bot{token}",
                timeout=httpx.Timeout(20.0, connect=3.0),
            ) as client:
                response = client.post("/sendPhoto", data=data, files=files)
                return self._parse_photo_response(response)
        except (httpx.TimeoutException, httpx.NetworkError) as error:
            raise TransientDestinationError(
                "Telegram is temporarily unreachable.", code="telegram_unreachable"
            ) from error

    @classmethod
    def _parse_photo_response(cls, response: httpx.Response) -> DeliveryResult:
        if response.status_code in {400, 413}:
            try:
                payload = TelegramErrorResponse.model_validate(response.json())
                description = (payload.description or "").upper().removeprefix("BAD REQUEST: ")
            except (ValueError, ValidationError):
                description = ""
            if response.status_code == 413 or description in _PHOTO_REJECTIONS:
                raise DestinationImageRejectedError("Telegram rejected the review-card image.")
        return cls._parse_response(response)

    def configure_bot(self, webhook_url: str, webhook_secret: str) -> None:
        self._post_configuration(
            "/setWebhook",
            {
                "url": webhook_url,
                "secret_token": webhook_secret,
                "allowed_updates": ["message", "channel_post"],
            },
        )
        self._post_configuration(
            "/setMyCommands",
            {
                "commands": [
                    {
                        "command": "connect",
                        "description": "Connect this chat using a one-time dashboard code",
                    }
                ]
            },
        )

    def _post_configuration(self, path: str, payload: Mapping[str, object]) -> None:
        try:
            if self._client is not None:
                response = self._client.post(path, json=payload)
            else:
                token = quote(self._bot_token, safe=":")
                with httpx.Client(
                    base_url=f"https://api.telegram.org/bot{token}",
                    timeout=httpx.Timeout(10.0, connect=3.0),
                ) as client:
                    response = client.post(path, json=payload)
        except (httpx.TimeoutException, httpx.NetworkError) as error:
            raise TransientDestinationError(
                "Telegram is temporarily unreachable.", code="telegram_unreachable"
            ) from error
        if response.status_code in {401, 403}:
            raise DestinationNeedsAttentionError(
                "Telegram rejected the configured bot token.", code="telegram_invalid_bot_token"
            )
        if response.status_code == 429 or response.status_code >= 500:
            raise TransientDestinationError(
                "Telegram is temporarily unavailable.", code="telegram_unavailable"
            )
        if response.is_error:
            raise PermanentDestinationError(
                "Telegram rejected the bot configuration.", code="telegram_configuration_rejected"
            )
        try:
            parsed = TelegramBooleanResponse.model_validate(response.json())
        except (ValueError, ValidationError) as error:
            raise PermanentDestinationError(
                "Telegram returned an invalid response.", code="telegram_invalid_response"
            ) from error
        if not parsed.ok or parsed.result is not True:
            raise PermanentDestinationError(
                "Telegram rejected the bot configuration.", code="telegram_configuration_rejected"
            )

    @staticmethod
    def _parse_response(response: httpx.Response) -> DeliveryResult:
        if response.status_code == 429:
            retry_after: int | None = None
            try:
                payload = cast(Mapping[str, Any], response.json())
                parameters = TelegramErrorResponse.model_validate(payload).parameters
                retry_after = parameters.retry_after if parameters is not None else None
            except (ValueError, ValidationError):
                retry_after = None
            raise DestinationRateLimitedError(
                "Telegram rate-limited this request.", retry_after_seconds=retry_after
            )
        if response.status_code in {401, 403}:
            raise DestinationNeedsAttentionError(
                "Telegram can no longer post to this chat.", code="telegram_access_denied"
            )
        if response.status_code >= 500:
            raise TransientDestinationError(
                "Telegram is temporarily unavailable.", code="telegram_unavailable"
            )
        if response.is_error:
            raise PermanentDestinationError(
                "Telegram rejected this message.", code="telegram_rejected"
            )
        try:
            payload = cast(Mapping[str, Any], response.json())
            parsed = TelegramSendResponse.model_validate(payload)
        except (ValueError, ValidationError) as error:
            raise PermanentDestinationError(
                "Telegram returned an invalid response.", code="telegram_invalid_response"
            ) from error
        if not parsed.ok or parsed.result is None:
            raise PermanentDestinationError(
                "Telegram rejected this message.", code="telegram_rejected"
            )
        return DeliveryResult(provider_message_id=str(parsed.result.message_id))


def get_telegram_client(app: Flask) -> TelegramClient:
    configured = app.extensions.get(_CLIENT_KEY)
    if configured is not None:
        return cast(TelegramClient, configured)
    return TelegramClient(cast(str, app.config["TELEGRAM_BOT_TOKEN"]))


def set_telegram_client(app: Flask, client: TelegramClient) -> None:
    app.extensions[_CLIENT_KEY] = client
