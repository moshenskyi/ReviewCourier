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

Messages use a native Block Kit review card with a rating-colored left border, bold app name
and review title, gold stars plus a numeric rating, and secondary date/version/language metadata.
New/edited/test labels appear above the card. A single block attachment supplies the color accent.
The body uses literal rich-text elements with preserved line breaks. Styling comes from fixed
block structure, so review strings cannot create mention/link elements or inject formatting.
The top-level text provides an escaped, readable fallback with Markdown/automatic parsing and
link/media previews disabled. Literal sections stay within 3000 UTF-16 units, context within 2000,
and fallback within 4000. Oversized content shows an excerpt marker and remains stored in full.
Review content comes from the notification-event snapshot. Network/5xx/429 failures retry through
the durable delivery lease; revoked or disabled hooks move the destination to needs-attention.
Preparation shares the persisted four-attempt, active-state, lease-expiry, early-retry and
concurrent-task guard with the other destination types.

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

Telegram automatically attempts review-card images for existing and new
Telegram destinations. Test and real individual-review deliveries build a bounded card DTO, render
a PNG from a fixed Jinja/CSS design in the Celery worker, and upload it through Telegram
`sendPhoto` with an empty caption. Card height adapts to display the complete review and its
details at a readable size, within bounded image dimensions. Edited-review cards show an explicit
label and the latest review-change date.

If the renderer is busy, Redis is unavailable, Chromium fails, the generated PNG is invalid or the
content exceeds image limits, delivery uses one bounded plain-text message. History distinguishes
image delivery from text fallback and records a sanitized fallback reason. Telegram rejection
explicitly attributable to image format or size also switches that delivery to text fallback.
Rate limits, access failures and network errors use the existing delivery-error and bounded-retry
rules. A fallback that exceeds one text message uses a clearly marked excerpt while preserving
the complete stored review. Successful text fallback counts as delivered.

Migration `0010_card_delivery_outcomes` adds nullable presentation/fallback fields without guessing
historical delivery formats. The legacy card preference is ignored and retained for rollback.
Fallback choices persist before text sending and survive retries. Image and text sends share the
provider's at-least-once limitation after acceptance and before success persistence. Task preparation
serializes competing claims and suppresses in-flight duplicates, expired leases and early retries.

Pause old workers/pollers, apply the migration and deploy the same image to every role. Rollback
removes the new presentation metadata while preserving destinations, legacy preferences, delivery
status and provider identifiers. Automated and production-runtime checks pass. Live Telegram and
phone-readability acceptance remains pending.

## Email

1. User enters destination email.
2. Send verification link/code.
3. Destination activates only after verification.
4. Transactional email provider handles delivery.

Implemented with Resend using the existing `RESEND_API_KEY` and `MAIL_FROM` configuration.
Each workspace has one email destination. Connecting or replacing the address creates a
`pending_verification` destination and a durable verification delivery. An eight-digit code
expires after 30 minutes, permits ten failed attempts and works once. PostgreSQL stores its
HMAC digest. The worker derives the code from the random challenge identifier and application
secret so Celery messages contain identifiers only. Local/test environments display the code
on the immediate response with `Cache-Control: no-store`.

Verification enables the default app rules. Pending addresses cannot receive tests or reviews.
Verification emails, tests and reviews use the same PostgreSQL delivery leases, Celery retries
and dashboard history. Each email uses `delivery-{delivery_id}` as its Resend idempotency key.
Resend retains these keys for 24 hours, so recovery after that interval can duplicate a message.
Replacement/disconnect cancels pending deliveries and invalidates the previous code.

Resend reference docs are available at https://resend.com/docs/api-reference/emails/send-email
and https://resend.com/docs/dashboard/emails/idempotency-keys.

Review/test emails send both a responsive, table-based HTML body and an equivalent explicit
plain-text alternative. They include the full event-snapshot title/body, rating, author, app,
UTC review/edit date and available version/language. The subject identifies app and notification
type. HTML is autoescaped by the fixed Jinja template; multiline text is preserved and no remote
images, scripts or review-provided links are added. Verification and password-reset emails retain
their existing plain-text formats. No new configuration or migration is required.

For new-review templates, the date is provider-created time, otherwise provider-updated time,
otherwise the event observation time. Edited templates use provider-updated time, otherwise
observation time. Missing authors become Anonymous reviewer; optional metadata is omitted.

When deploying changed email templates, check pending prior-version attempts and keep deployment
roles on one version. Resend binds an idempotency key to the request body. An ambiguous old send
already accepted by Resend can reject changed template content with `409`. Inspect any such failed
history row before queuing a new delivery to avoid duplicates. Ordinary retries on the same version
retain their delivery key and equivalent bodies.

## Generic Webhook

The current-release payload, complete new/edited/test examples and tested receiver verification
code are documented in [Webhook receiver guide](WEBHOOKS.md). Review-event IDs are UUIDs.

Signing:

```text
X-ReviewCourier-Timestamp: ...
X-ReviewCourier-Signature: sha256=<HMAC>
```

Sign canonical `timestamp + "." + raw_body`.

Each workspace has one generic webhook destination. The dashboard accepts an ASCII HTTPS URL
on port 443 and generates a 256-bit signing secret. Save the secret from the initial response,
which uses `Cache-Control: no-store`. The URL and secret are encrypted with the existing
destination/workspace/type-bound credentials envelope. The dashboard subsequently displays the
hostname. Disconnect/reconnect replaces the endpoint and generates a fresh signing secret.

`review.created` and `review.updated` events use the stored normalized review snapshot.
`id` identifies the notification event, `created_at` is UTC, and `data` contains `app` and
`review`. Tests use `test.notification` and their delivery identifier. JSON bodies are capped
at 128 KiB. Requests also include `X-ReviewCourier-Delivery-Id`, which stays stable across retries.
Receivers should compare the HMAC in constant time, reject timestamps outside a five-minute
window and deduplicate accepted deliveries by that identifier.

Before each send, the worker resolves and validates every returned IP, then connects directly
to one validated IP while retaining the original hostname for TLS certificate verification and
SNI. Private, loopback, link-local, multicast, reserved, cloud-metadata and IPv6 transition
addresses are blocked. Environment proxies are bypassed. Redirects are disabled and response
bodies are never read. Connections and socket operations time out after five seconds, with a
20-second Celery soft limit and 25-second hard limit covering the full attempt, including DNS.
429, 408, network failures and 5xx responses retry through the existing pipeline, up to four
attempts. Permanent failures or exhausted retries require attention and stop automatic sends
until a user reconnects or sends a test.

Pause old workers/pollers, apply migration `0008_email_webhook`, then deploy the same updated
image to web, worker and poller roles before accepting new email/webhook connections.
Downgrading it removes email/webhook destinations, challenges, rules and associated delivery
history. Existing Slack/Telegram destinations are preserved.

Custom webhook implementation must satisfy `docs/SECURITY.md` SSRF requirements.

## Destination abstraction

```python
class DestinationAdapter(Protocol):
    def send_review(self, destination, review) -> DeliveryResult: ...
    def send_digest(self, destination, digest) -> DeliveryResult: ...
    def send_test(self, destination) -> DeliveryResult: ...
```

Provider failures are mapped to stable application errors rather than leaking raw SDK errors through the codebase.
