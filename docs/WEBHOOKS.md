# ReviewCourier webhooks — current-release format

ReviewCourier sends one HTTPS `POST` with `Content-Type: application/json` for each matching
new/edited review or dashboard test. This documents the existing payload; no new version field
or schema migration is introduced. Receiver code should tolerate additional object fields.

## Payload and identifiers

| Field | Meaning |
|---|---|
| `event` | `review.created`, `review.updated`, or `test.notification`. |
| `id` | Notification-event UUID for reviews; delivery UUID for tests. An edit creates a new event ID. |
| `created_at` | UTC ISO 8601 time when ReviewCourier observed the event, or queued the test. This is not the signing timestamp or necessarily the review date. |
| `data.app` | Review app's UUID, package name and current display name. Tests contain only the sample display name. |
| `data.review` | Complete normalized snapshot of that review revision. Tests contain only sample rating/body. |

Real review snapshots contain `provider` (`google_play`), `external_id`, integer `rating` (1–5),
and `body`. `title`, `author_name`, `locale`, `country`, `app_version_name`, `app_version_code`,
`device`, `provider_created_at` and `provider_updated_at` can be null; handle absent optional
fields too. Version codes are strings. Provider dates, when available, are ISO 8601 timestamps.
Google Play currently supplies no country. Test notifications deliberately have a smaller shape.
Treat all review strings as untrusted data and escape them wherever displayed.

These complete examples are compared with actual prepared payloads by automated contract tests.
Pretty-printing below is for readability; signature verification uses the exact received bytes.

### `review.created`

```json
{
  "event": "review.created",
  "id": "11111111-1111-4111-8111-111111111111",
  "created_at": "2026-11-15T10:00:00+00:00",
  "data": {
    "app": {
      "id": "22222222-2222-4222-8222-222222222222",
      "package_name": "com.example.polling",
      "display_name": "Polling"
    },
    "review": {
      "provider": "google_play",
      "external_id": "review-1",
      "rating": 5,
      "title": "Really useful update",
      "body": "Line one\nNotifications help our team. 😀",
      "author_name": "Alex Morgan",
      "locale": "en-US",
      "country": null,
      "app_version_name": "2.4.1",
      "app_version_code": "20401",
      "device": "pixel",
      "provider_created_at": "2026-11-14T12:30:00+00:00",
      "provider_updated_at": "2026-11-14T12:30:00+00:00"
    }
  }
}
```

### `review.updated`

```json
{
  "event": "review.updated",
  "id": "33333333-3333-4333-8333-333333333333",
  "created_at": "2026-11-15T11:00:00+00:00",
  "data": {
    "app": {
      "id": "22222222-2222-4222-8222-222222222222",
      "package_name": "com.example.polling",
      "display_name": "Polling"
    },
    "review": {
      "provider": "google_play",
      "external_id": "review-1",
      "rating": 4,
      "title": "Really useful update",
      "body": "Edited feedback\nStill useful; please improve search. 😀",
      "author_name": "Alex Morgan",
      "locale": "en-US",
      "country": null,
      "app_version_name": "2.4.1",
      "app_version_code": "20401",
      "device": "pixel",
      "provider_created_at": "2026-11-15T10:30:00+00:00",
      "provider_updated_at": "2026-11-15T10:30:00+00:00"
    }
  }
}
```

### `test.notification`

```json
{
  "event": "test.notification",
  "id": "44444444-4444-4444-8444-444444444444",
  "created_at": "2026-11-15T12:00:00+00:00",
  "data": {
    "app": {"display_name": "Example App"},
    "review": {
      "rating": 5,
      "body": "Test notification from ReviewCourier."
    }
  }
}
```

## Signature verification

The dashboard shows a random signing secret once when connecting the endpoint. Store that exact
string in your secret store; use its UTF-8 bytes as the HMAC key without base64-decoding it.
Reconnect generates a new secret. Never log the secret or expose it in a browser.

Each request has these headers (header names are case-insensitive):

```text
X-ReviewCourier-Timestamp: <Unix seconds for this attempt>
X-ReviewCourier-Signature: sha256=<64 lowercase hex characters>
X-ReviewCourier-Delivery-Id: <delivery UUID, stable across retries>
```

Compute HMAC-SHA-256 over `timestamp_bytes + b"." + raw_request_body`. Compare signatures in
constant time. Check a five-minute timestamp window in both directions using a synchronized
clock. Verify before parsing JSON; parsing and reserializing changes the signed bytes.
For example, this standard-library Python function verifies the headers and body:

```python
import hashlib
import hmac


def verify_signature(raw_body: bytes, timestamp: str, signature: str, secret: str, now: int) -> bool:
    if not (timestamp.isascii() and timestamp.isdigit() and 1 <= len(timestamp) <= 12):
        return False
    if abs(now - int(timestamp)) > 300:
        return False
    expected = "sha256=" + hmac.new(
        secret.encode("utf-8"), timestamp.encode("ascii") + b"." + raw_body, hashlib.sha256
    ).hexdigest()
    return hmac.compare_digest(expected.encode("ascii"), signature.encode("utf-8"))
```

Enforce an appropriate inbound body limit: ReviewCourier permits at most 128 KiB of JSON per
request. JSON is UTF-8, uses literal Unicode, and can contain multiline strings. Do not assume
the sample object-key order or whitespace is required.

## Receiver acknowledgement, deduplication and retries

1. Read the raw bytes, verify timestamp/signature, validate the JSON shape and delivery UUID,
   and reject unexpected event types. Return `400`/`401` for invalid input.
2. In one database transaction, insert a durable inbox/job with a unique constraint on
   `(configured_endpoint, X-ReviewCourier-Delivery-Id)`. Do not rely on an in-memory set.
   An already accepted delivery returns `2xx` without performing its side effect again.
   Use the event `id` to correlate the same review revision; `external_id` identifies the
   provider review across edits. Different edits have different event/delivery IDs.
3. Return `2xx` promptly after durable acceptance; do lengthy work asynchronously. Commit
   acceptance and work together so a crash cannot acknowledge a lost job. If durable storage
   is temporarily unavailable, return `503` so ReviewCourier can retry.

Delivery is at least once. `408`, `429`, network errors and `5xx` retry with a durable lease and
bounded backoff, up to four persisted attempts. A `429` may include integer `Retry-After` seconds
(capped at one hour). Other non-`2xx` responses, including redirects, fail permanently.
Exhausted/permanent failures appear in dashboard history and require destination attention.
No redirect is followed and response bodies are not read.

The delivery UUID and event ID stay stable across retries. A new attempt has a fresh signing
timestamp/signature. Review content uses the stored event snapshot even if the review changes
again; the app's display name is read at preparation time and can change if renamed. Do not
require the complete body or signature to be byte-identical across retries. A worker crash
after your receiver accepts the request but before ReviewCourier records success can resend
the same delivery. Deduplication must still succeed with a fresh timestamp. Disconnect cancels
pending deliveries and deletes credentials; a network request already in flight can still arrive.

SSRF protection allows only public HTTPS endpoints on port 443 with valid TLS. Private staging
receivers, localhost and tunnels resolving to private addresses cannot be destinations.

## Staging acceptance

Use a controlled public HTTPS receiver that implements the verification and durable inbox above.
Connect it, save the secret once, send a dashboard test, then deliver a new and edited review.
Check the exact raw bodies/signatures and dashboard Delivered rows. On one controlled request,
return `503` once and accept the retry; verify stable IDs and one receiver side effect. Finally
disconnect and confirm subsequent polls create no webhook sends. Use synthetic, clearly labelled
review fixtures when real provider edits are impractical; record that limitation separately.
