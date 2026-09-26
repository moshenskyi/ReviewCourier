# Integrations

## Google Play

Primary source: Google Play Developer API, reviews endpoint.

Official docs:

- https://developers.google.com/android-publisher/api-ref/rest/v3/reviews/list
- https://developers.google.com/android-publisher/authorization
- https://developers.google.com/android-publisher/getting_started

### Connection UX

```text
Connect with Google
→ OAuth callback
→ user enters/selects package
→ test reviews.list access
→ Connected
```

Use OAuth 2.0 web-server flow for the SaaS. Request the minimum useful scope and explain why it is needed.

Do not make service-account JSON upload the standard onboarding route.

Implemented OAuth contract:

- request `openid email` to validate and label the selected Google identity;
- request `https://www.googleapis.com/auth/androidpublisher`, which the reviews endpoint requires;
- request offline access and explicit consent so background polling can receive a refresh token;
- use PKCE S256 and store Authlib-generated OAuth state/code-verifier data in Redis for ten
  minutes;
- derive the exact callback from configured `PUBLIC_BASE_URL`, not an untrusted request host;
- store only validated token fields in a versioned AES-GCM envelope bound to the workspace and
  provider-connection IDs.

The review mapper selects the most recently modified user comment, treats an embedded tab as
Google's documented title/body separator, and leaves country unset because `reviews.list` does
not provide it. Package verification intentionally uses `reviews.list?maxResults=1`; an empty
review list is still valid proof of access.

### Polling

There is no review webhook assumed for MVP; reviews are polled.

Cron polling:

```text
hosting-provider cron starts a finite process
→ find apps where next_poll_at <= now
→ claim rows with `FOR UPDATE SKIP LOCKED`
→ persist a random lease token and 15-minute expiry
→ poll each claimed app while isolating per-app failures
→ on success, clear the lease and set next_poll_at to frequency + jitter
→ dispatch durable deliveries to Celery
→ record execution counters and exit
```

The initial Railway schedule is `0 17 * * *` UTC and can be changed without application changes.
The cron process holds a PostgreSQL advisory lock for its complete execution.

A cron process accepts only its matching, unexpired lease token; stale claims do no provider work.
Abandoned claims become due
again after expiry. Provider calls happen without holding a database transaction open.

### Review dedupe

Unique:

```text
(app_id, provider, external_review_id)
```

Edited review detection:

1. provider update timestamp when trustworthy;
2. otherwise normalized content hash.

Only create an update event when meaningful normalized fields changed.

Implemented meaningful fields are rating, title/body, author, locale/country, app version and
device. Provider timestamps and raw-payload-only changes update observation metadata but do not
create an edit event. Each created/edited revision gets a durable notification event for later
delivery milestones.

### Retry

Retry with exponential backoff + jitter:

```text
429
5xx
timeouts/transient network errors
```

Needs-attention instead of endless retry:

```text
invalid/revoked OAuth
403 permission failure
persistent app access error
```

The finite poller records a transient failure, releases the app lease, and schedules the next
normal poll. Invalid authorization/permission and permanent response failures clear the lease and
move health to `needs_attention` with a sanitized stored message. Transient destination delivery
failures continue to use Celery retries with exponential backoff and jitter.

## Slack

Production direction: OAuth 2.0.

Docs:

- https://api.slack.com/authentication/oauth-v2
- https://api.slack.com/messaging/webhooks

Preferred simple scope:

- incoming webhook or minimum bot permissions needed for selected behavior.

Implemented scope: `incoming-webhook` only. Slack's OAuth channel picker returns a channel-bound
webhook URL. ReviewCourier validates the grant, encrypts the webhook URL with destination-bound
associated data and never returns it to the browser. The exact callback is
`{PUBLIC_BASE_URL}/dashboard/destinations/slack/callback`.

Messages are JSON `text` payloads with Slack control characters escaped so untrusted review text
cannot create mentions or links. Network/5xx/429 failures retry through the durable delivery
lease; revoked or disabled hooks move the destination to needs-attention.

UX:

```text
Connect Slack
→ Slack OAuth
→ user chooses/authorizes channel
→ store encrypted connection data
→ Send test
```

## Discord

MVP: incoming webhook.

Docs:

- https://docs.discord.com/developers/resources/webhook

UX:

```text
Server Settings
→ Integrations
→ Webhooks
→ New Webhook
→ Copy URL
→ paste into ReviewCourier
→ Test
```

Webhook URL is a secret: encrypt it and never display it again in full.

## Telegram

One platform bot.

UX:

1. Dashboard creates single-use connect code.
2. User opens bot/adds it to group.
3. User sends `/connect CODE`.
4. Incoming Telegram update provides `chat_id`.
5. Bind chat to workspace destination.
6. Invalidate code.
7. Send confirmation/test.

For Telegram channels, document required bot admin permission to post.

Do not ask customers for their own Telegram bot tokens.

Implemented configuration:

```text
TELEGRAM_BOT_TOKEN
TELEGRAM_BOT_USERNAME
TELEGRAM_WEBHOOK_SECRET
```

In production, register exactly this HTTPS webhook URL with Telegram:

```text
{PUBLIC_BASE_URL}/webhooks/telegram
```

Configure both the webhook and the bot's supported command menu idempotently from the deployed
environment:

```text
flask --app wsgi:app telegram configure
```

The command derives the webhook URL from `PUBLIC_BASE_URL`, registers `message` and
`channel_post` updates with `TELEGRAM_WEBHOOK_SECRET`, and publishes `/connect` in Telegram's
command menu. It reads the bot token and secret from environment configuration and never prints
them. Re-run it after changing the public URL, webhook secret or supported commands.

Pass `TELEGRAM_WEBHOOK_SECRET` as Bot API `setWebhook.secret_token` and subscribe to `message`
and `channel_post` updates. The application rejects requests without the matching
`X-Telegram-Bot-Api-Secret-Token` header. The secret must use only `A-Z`, `a-z`, `0-9`, `_` and
`-`, matching Telegram's Bot API restriction.

Connection codes are URL-safe, single-use, expire after 15 minutes and are stored only as keyed
SHA-256 digests. Telegram update IDs are persisted for replay protection. Chat identifiers are
stored inside the same versioned AES-GCM envelope used for other provider credentials and are
bound to destination/workspace/type through authenticated associated data.

When `/connect` or `/start` arrives without a valid code, the webhook response directs the user
to generate a fresh code in Dashboard → Destinations instead of silently ignoring the command.

Review and test messages are queued in PostgreSQL before dispatch. Web actions and the daily
poller dispatch queued deliveries, while transient delivery retries use Celery's retry mechanism
with the same durable lease. Telegram does not offer an application-supplied
idempotency key for `sendMessage`, so a worker crash after Telegram accepts a message but before
the database commit can still produce a duplicate; leases prevent concurrent sends and minimize
that unavoidable window.

Messages use plain Bot API text without `parse_mode`, so review text cannot inject Telegram
Markdown or HTML. Link previews are disabled and text is bounded to Telegram's message limit.

Manual test deliveries render a clearly labeled 1200×630 sample review card from a safe DTO and
Jinja template in the Celery worker, then upload the PNG through Telegram `sendPhoto`. If Chromium
rendering fails, delivery falls back to the equivalent plain-text sample.

## Email

1. User enters destination email.
2. Send verification link/code.
3. Destination activates only after verification.
4. Transactional email provider handles delivery.

## Generic Webhook

Request shape:

```json
{
  "event": "review.created",
  "id": "evt_...",
  "created_at": "2026-09-07T08:00:00Z",
  "data": {
    "app": {},
    "review": {}
  }
}
```

Signing:

```text
X-ReviewCourier-Timestamp: ...
X-ReviewCourier-Signature: sha256=<HMAC>
```

Sign canonical `timestamp + "." + raw_body`.

Custom webhook implementation must satisfy `docs/SECURITY.md` SSRF requirements.

## Destination abstraction

```python
class DestinationAdapter(Protocol):
    def send_review(self, destination, review) -> DeliveryResult: ...
    def send_digest(self, destination, digest) -> DeliveryResult: ...
    def send_test(self, destination) -> DeliveryResult: ...
```

Provider failures are mapped to stable application errors rather than leaking raw SDK errors through the codebase.
