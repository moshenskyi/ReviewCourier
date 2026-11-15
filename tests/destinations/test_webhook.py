import hashlib
import hmac
import ipaddress
import re
import socket
import ssl
from collections.abc import Callable
from pathlib import Path
from typing import Any, cast
from uuid import uuid4

import pytest
from pytest import MonkeyPatch

from app.destinations import webhook
from app.destinations.domain import WebhookMessage
from app.destinations.errors import (
    DestinationError,
    DestinationRateLimitedError,
    PermanentDestinationError,
    TransientDestinationError,
)


def test_documented_receiver_verifies_raw_body_and_timestamp_window() -> None:
    guide = (Path(__file__).parents[2] / "docs/WEBHOOKS.md").read_text()
    snippet = re.search(r"```python\n(.*?)\n```", guide, re.S)
    assert snippet is not None
    namespace: dict[str, object] = {}
    exec(compile(snippet[1], "docs/WEBHOOKS.md", "exec"), namespace)
    verify = cast(Callable[[bytes, str, str, str, int], bool], namespace["verify_signature"])
    body = b'{"event":"test.notification"}'
    secret = "exact-utf8-secret"
    timestamp = "1800000000"
    signature = (
        "sha256="
        + hmac.new(secret.encode(), timestamp.encode() + b"." + body, hashlib.sha256).hexdigest()
    )
    for now in (1_800_000_000, 1_800_000_300, 1_799_999_700):
        assert verify(body, timestamp, signature, secret, now)
    assert not verify(body, timestamp, signature, secret, 1_800_000_301)
    assert not verify(body, timestamp, signature, secret, 1_799_999_699)
    assert not verify(body + b" ", timestamp, signature, secret, 1_800_000_000)
    assert not verify(body, timestamp, signature, "wrong-secret", 1_800_000_000)
    for invalid in ("", "-1", "١٨٠٠٠٠٠٠٠٠", "9" * 100):
        assert not verify(body, invalid, signature, secret, 1_800_000_000)
    for invalid in ("", "sha256=nope", "🔒"):
        assert not verify(body, timestamp, invalid, secret, 1_800_000_000)


def test_webhook_retry_keeps_delivery_id_and_refreshes_signature(monkeypatch: MonkeyPatch) -> None:
    requests: list[tuple[bytes, dict[str, str]]] = []

    class FakeConnection:
        def __init__(self, host: str, address: str) -> None:
            pass

        def request(
            self, method: str, target: str, *, body: bytes, headers: dict[str, str]
        ) -> None:
            requests.append((body, headers))

        def getresponse(self) -> "FakeResponse":
            return FakeResponse(503 if len(requests) == 1 else 204)

        def close(self) -> None:
            pass

    def lookup(*_args: object, **_kwargs: object) -> object:
        return _dns(["93.184.216.34"])

    monkeypatch.setattr(socket, "getaddrinfo", lookup)
    monkeypatch.setattr(webhook, "_PinnedHTTPSConnection", FakeConnection)
    monkeypatch.setattr(webhook.time, "time", lambda: 1_800_000_000 + len(requests))
    message = _message()
    with pytest.raises(TransientDestinationError):
        webhook.WebhookClient().send(message)
    assert webhook.WebhookClient().send(message).provider_message_id == "accepted"
    assert requests[0][0] == requests[1][0] == message.body
    assert (
        requests[0][1]["X-ReviewCourier-Delivery-Id"]
        == requests[1][1]["X-ReviewCourier-Delivery-Id"]
        == str(message.delivery_id)
    )
    assert (
        requests[0][1]["X-ReviewCourier-Timestamp"] != requests[1][1]["X-ReviewCourier-Timestamp"]
    )
    assert (
        requests[0][1]["X-ReviewCourier-Signature"] != requests[1][1]["X-ReviewCourier-Signature"]
    )


@pytest.mark.parametrize(
    "url",
    [
        "http://example.com/hook",
        "https://localhost/hook",
        "https://a.localhost/hook",
        "https://127.0.0.1/",
        "https://10.0.0.1/",
        "https://172.16.0.1/",
        "https://192.168.1.1/",
        "https://169.254.169.254/",
        "https://0.0.0.0/",
        "https://[::1]/",
        "https://[fc00::1]/",
        "https://[fe80::1]/",
        "https://[::ffff:127.0.0.1]/",
        "https://[64:ff9b::7f00:1]/",
        "https://[2002:7f00:1::]/",
        "https://224.0.0.1/",
        "https://example.com:8443/",
        "https://user:pass@example.com/",
        "https://example.com/#fragment",
        "https://example.com/\r\nX-Key:x",
        "https://example.com\\@127.0.0.1/",
        "https://%31%32%37.0.0.1/",
        "https://[::1",
        "https://168.63.129.16/",
        "https://" + "a" * 64 + ".example.com/",
        "https://example..com/",
    ],
)
def test_rejects_unsafe_urls(url: str) -> None:
    with pytest.raises(DestinationError):
        webhook.validate_webhook_url(url)


def _dns(addresses: list[str]) -> list[tuple[int, int, int, str, tuple[str, int]]]:
    return [
        (
            socket.AF_INET6 if ":" in address else socket.AF_INET,
            socket.SOCK_STREAM,
            6,
            "",
            (address, 443),
        )
        for address in addresses
    ]


def _message() -> WebhookMessage:
    return WebhookMessage(
        "https://reviews.example.com/hook?key=secret-path",
        "s" * 43,
        b'{"event":"review.created"}',
        uuid4(),
    )


@pytest.mark.parametrize(
    "blocked",
    [
        "127.0.0.1",
        "10.0.0.1",
        "169.254.169.254",
        "::1",
        "::ffff:10.0.0.1",
        "64:ff9b::a00:1",
        "2002:a00:1::",
        "ff02::1",
    ],
)
def test_validates_every_dns_result_before_connecting(
    monkeypatch: MonkeyPatch, blocked: str
) -> None:
    def lookup(*_args: object, **_kwargs: object) -> object:
        return _dns(["93.184.216.34", blocked])

    monkeypatch.setattr(socket, "getaddrinfo", lookup)

    def reject_connection(*_args: object) -> None:
        raise AssertionError("A blocked address must never reach the connection.")

    monkeypatch.setattr(webhook, "_PinnedHTTPSConnection", reject_connection)
    with pytest.raises(PermanentDestinationError, match="blocked"):
        webhook.WebhookClient().send(_message())


class FakeResponse:
    def __init__(self, status: int) -> None:
        self.status = status

    def getheader(self, name: str, default: str) -> str:
        assert name == "Retry-After"
        return "60"

    def read(self, *_args: object) -> bytes:
        raise AssertionError("Webhook response bodies must never be read.")

    def close(self) -> None:
        pass


@pytest.mark.parametrize("status", [204, 302, 429, 503, 400])
def test_webhook_signature_pinning_redirects_and_statuses(
    monkeypatch: MonkeyPatch, status: int
) -> None:
    connections: list[tuple[str, str]] = []
    captured: dict[str, Any] = {}
    lookups: list[str] = []

    def lookup(host: str, *_args: object, **_kwargs: object) -> object:
        lookups.append(host)
        return _dns(["93.184.216.34"])

    class FakeConnection:
        def __init__(self, host: str, address: str) -> None:
            connections.append((host, address))

        def request(
            self, method: str, target: str, *, body: bytes, headers: dict[str, str]
        ) -> None:
            captured.update(method=method, target=target, body=body, headers=headers)

        def getresponse(self) -> FakeResponse:
            return FakeResponse(status)

        def close(self) -> None:
            captured["closed"] = True

    monkeypatch.setattr(socket, "getaddrinfo", lookup)
    monkeypatch.setattr(webhook, "_PinnedHTTPSConnection", FakeConnection)
    monkeypatch.setattr(webhook.time, "time", lambda: 1_800_000_000)
    message = _message()
    if status == 204:
        assert webhook.WebhookClient().send(message).provider_message_id == "accepted"
    else:
        error_type = (
            DestinationRateLimitedError
            if status == 429
            else (TransientDestinationError if status == 503 else PermanentDestinationError)
        )
        with pytest.raises(error_type):
            webhook.WebhookClient().send(message)
    assert connections == [("reviews.example.com", "93.184.216.34")]
    assert lookups == ["reviews.example.com"]
    assert captured["target"] == "/hook?key=secret-path" and captured["closed"]
    assert captured["body"] == message.body
    headers = cast(dict[str, str], captured["headers"])
    assert headers["X-ReviewCourier-Delivery-Id"] == str(message.delivery_id)
    assert headers["X-ReviewCourier-Timestamp"] == "1800000000"
    expected = hmac.new(
        message.signing_secret.encode(), b"1800000000." + message.body, hashlib.sha256
    ).hexdigest()
    assert headers["X-ReviewCourier-Signature"] == "sha256=" + expected


def test_pinned_connection_preserves_tls_hostname(monkeypatch: MonkeyPatch) -> None:
    captured: dict[str, object] = {}
    raw_socket = cast(socket.socket, object())
    tls_socket = cast(ssl.SSLSocket, object())

    def connect(address: tuple[str, int], *, timeout: float) -> socket.socket:
        captured.update(address=address, timeout=timeout)
        return raw_socket

    class FakeContext:
        def wrap_socket(self, sock: socket.socket, *, server_hostname: str) -> ssl.SSLSocket:
            assert sock is raw_socket
            captured["hostname"] = server_hostname
            return tls_socket

    monkeypatch.setattr(socket, "create_connection", connect)
    monkeypatch.setattr(ssl, "create_default_context", FakeContext)
    connection = webhook._PinnedHTTPSConnection("reviews.example.com", "93.184.216.34")  # pyright: ignore[reportPrivateUsage]
    connection.connect()
    assert captured == {
        "address": ("93.184.216.34", 443),
        "timeout": 5.0,
        "hostname": "reviews.example.com",
    }
    assert connection.sock is tls_socket


def test_dns_failures_are_retryable_and_rebinding_is_rechecked(monkeypatch: MonkeyPatch) -> None:
    def fail(*_args: object, **_kwargs: object) -> None:
        raise socket.gaierror("sensitive DNS data")

    monkeypatch.setattr(socket, "getaddrinfo", fail)
    with pytest.raises(TransientDestinationError, match="DNS lookup failed"):
        webhook.WebhookClient().send(_message())
    replies = iter([_dns(["93.184.216.34"]), _dns(["127.0.0.1"])])

    def lookup(*_args: object, **_kwargs: object) -> object:
        return next(replies)

    monkeypatch.setattr(socket, "getaddrinfo", lookup)
    assert webhook._resolve_public_address("reviews.example.com") == "93.184.216.34"  # pyright: ignore[reportPrivateUsage]
    with pytest.raises(PermanentDestinationError):
        webhook._resolve_public_address("reviews.example.com")  # pyright: ignore[reportPrivateUsage]


@pytest.mark.parametrize("address", ["8.8.8.8", "2606:4700:4700::1111"])
def test_allows_public_ipv4_and_ipv6(address: str) -> None:
    webhook._require_public_address(ipaddress.ip_address(address))  # pyright: ignore[reportPrivateUsage]
