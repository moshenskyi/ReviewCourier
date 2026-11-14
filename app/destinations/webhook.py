import hashlib
import hmac
import http.client
import ipaddress
import re
import socket
import ssl
import time
from typing import cast
from urllib.parse import SplitResult, urlsplit

from flask import Flask

from app.destinations.domain import DeliveryResult, WebhookMessage
from app.destinations.errors import (
    DestinationError,
    DestinationRateLimitedError,
    PermanentDestinationError,
    TransientDestinationError,
)

_EXTENSION_KEY = "reviewcourier.webhook_client"
_TIMEOUT = 5.0


def validate_webhook_url(value: str) -> SplitResult:
    try:
        parsed = urlsplit(value)
        host = parsed.hostname or ""
        if (
            not value.isascii()
            or len(value) > 2048
            or re.search(r"[\s\\\x00-\x1f\x7f]", value)
            or parsed.scheme != "https"
            or not host
            or parsed.username is not None
            or parsed.password is not None
            or parsed.port not in (None, 443)
            or parsed.fragment
            or "%" in host
            or not re.fullmatch(r"[A-Za-z0-9.:-]+", host)
            or host.rstrip(".").casefold() == "localhost"
            or host.rstrip(".").casefold().endswith(".localhost")
        ):
            raise ValueError
        try:
            address = ipaddress.ip_address(host)
        except ValueError:
            dns_name = host.rstrip(".")
            if len(dns_name) > 253 or any(
                re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?", label) is None
                for label in dns_name.split(".")
            ):
                raise ValueError from None
        else:
            _require_public_address(address)
    except ValueError:
        raise DestinationError(
            "Enter a public HTTPS URL on port 443 without credentials or a fragment.",
            code="webhook_url_invalid",
        ) from None
    return parsed


def _require_public_address(address: ipaddress.IPv4Address | ipaddress.IPv6Address) -> None:
    if (
        not address.is_global
        or address.is_multicast
        or address.is_reserved
        or address == ipaddress.IPv4Address("168.63.129.16")
        or (
            isinstance(address, ipaddress.IPv6Address)
            and (
                address not in ipaddress.IPv6Network("2000::/3")
                or address.sixtofour is not None
                or address.teredo is not None
            )
        )
    ):
        raise ValueError("Webhook address must be public.")


def _resolve_public_address(host: str) -> str:
    try:
        results = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
        if not results:
            raise OSError
        for result in results:
            _require_public_address(ipaddress.ip_address(result[4][0]))
    except ValueError:
        raise PermanentDestinationError(
            "Webhook resolved to a blocked address.", code="webhook_address_blocked"
        ) from None
    except OSError:
        raise TransientDestinationError(
            "Webhook DNS lookup failed.", code="webhook_dns_failed"
        ) from None
    return str(results[0][4][0])


class _PinnedHTTPSConnection(http.client.HTTPSConnection):
    def __init__(self, host: str, address: str) -> None:
        super().__init__(host, port=443, timeout=_TIMEOUT)
        self._address = address

    def connect(self) -> None:
        # Connect to the validated IP while verifying TLS against the original hostname.
        raw_socket = socket.create_connection((self._address, 443), timeout=_TIMEOUT)
        try:
            self.sock = ssl.create_default_context().wrap_socket(
                raw_socket, server_hostname=self.host
            )
        except Exception:
            raw_socket.close()
            raise


class WebhookClient:
    def send(self, message: WebhookMessage) -> DeliveryResult:
        parsed = validate_webhook_url(message.url)
        host = parsed.hostname
        assert host is not None
        address = _resolve_public_address(host)
        timestamp = str(int(time.time()))
        signature = hmac.new(
            message.signing_secret.encode(),
            timestamp.encode() + b"." + message.body,
            hashlib.sha256,
        ).hexdigest()
        headers = {
            "Content-Type": "application/json",
            "User-Agent": "ReviewCourier/1.0",
            "X-ReviewCourier-Timestamp": timestamp,
            "X-ReviewCourier-Signature": f"sha256={signature}",
            "X-ReviewCourier-Delivery-Id": str(message.delivery_id),
        }
        connection = _PinnedHTTPSConnection(host, address)
        try:
            target = parsed.path or "/"
            if parsed.query:
                target += "?" + parsed.query
            connection.request("POST", target, body=message.body, headers=headers)
            response = connection.getresponse()
            status = response.status
            retry_after = response.getheader("Retry-After", "") or ""
            # The response body is never read, including on redirects and errors.
            response.close()
        except (OSError, http.client.HTTPException, ValueError):
            raise TransientDestinationError(
                "Webhook request failed.", code="webhook_unavailable"
            ) from None
        finally:
            connection.close()
        if status == 429:
            seconds = (
                int(retry_after)
                if len(retry_after) <= 4 and retry_after.isascii() and retry_after.isdigit()
                else None
            )
            raise DestinationRateLimitedError(
                "Webhook rate limited this message.",
                retry_after_seconds=min(seconds, 3600) if seconds is not None else None,
            )
        if status >= 500 or status == 408:
            raise TransientDestinationError(
                "Webhook is temporarily unavailable.", code="webhook_unavailable"
            )
        if not 200 <= status < 300:
            raise PermanentDestinationError(
                "Webhook rejected this message. Redirects are disabled.", code="webhook_rejected"
            )
        return DeliveryResult(provider_message_id="accepted")


def get_webhook_client(app: Flask) -> WebhookClient:
    configured = app.extensions.get(_EXTENSION_KEY)
    return cast(WebhookClient, configured) if configured is not None else WebhookClient()


def set_webhook_client(app: Flask, client: WebhookClient) -> None:
    app.extensions[_EXTENSION_KEY] = client
