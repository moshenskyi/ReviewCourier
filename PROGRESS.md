# PROGRESS.md — Session checkpoint

> This is the canonical resume point for a new AI-agent session.
> Update it at the end of every substantial implementation session.
> Completed prior milestones and dated session logs live in `WORK_HISTORY.md`.

Last updated: **2026-11-14**

## Current status

**Phase:** Implementation  
**Current milestone:** Milestone 5 — Slack + Email + Webhook, resumed after Milestone 6

**Code status:** The Milestone 5 implementation is complete in the uncommitted working tree.
Verified email and signed generic webhooks reuse the durable delivery pipeline. Existing
Milestone 6 review-card changes are retained. Staging/live acceptance remains pending.
Forgot-password/password-reset implementation is also complete, with migration
`0009_password_reset` applied to the local Compose database and rebuilt web/worker services
running. Staging email-link acceptance remains pending.

### Completed

- [x] Added tenant-scoped email connect, verification, test and disconnect flows. Destinations
  remain inactive until a single-use eight-digit code is verified, with 30-minute expiry and
  ten failed attempts. Verification messages use the durable delivery queue and stable Resend
  idempotency keys, with identifiers-only Celery messages.
- [x] Added generic webhook connect, test and disconnect flows, encrypted endpoint/signing
  configuration and a one-time, non-cacheable signing-secret display.
- [x] Added timestamped HMAC-SHA-256 JSON deliveries with stable event/delivery identifiers,
  normalized review snapshots and bounded payloads.
- [x] Enforced HTTPS/443, all-answer DNS/IP validation, pinned public-IP connections with verified
  hostname TLS, IPv6 transition/metadata blocking, disabled redirects/proxies, zero response-body
  reads, socket/task deadlines and bounded persisted retry attempts.
- [x] Added email/webhook dispatch, verification-message history, inactive-address filtering,
  stale/duplicate-claim suppression and expired in-flight lease recovery to the existing pipeline.
- [x] Verified reversible `0008_email_webhook` migration on PostgreSQL 17, schema/model agreement,
  competing delivery sessions and preservation of existing Slack/user/workspace data on rollback.
- [x] Ruff lint/format, strict Pyright, all 136 tests, full Python/npm dependency audits,
  history/current-source secret scans, CSS build and Compose validation pass. Chromium verified
  destination forms at desktop/mobile widths without horizontal overflow.
- [x] Built and smoke-tested the production image, including the new destination routes, patched
  runtime and Celery deadlines. The built-in Docker builder recovered the initial registry timeout.
- [x] Updated vulnerable existing runtime/build/development dependency pins to published fixes.
  Resend remains the existing email provider and no new application dependency was added.
- [x] Added forgot-password and reset forms, generic email-request confirmations, CSRF and
  per-IP/per-account rate limits. Reset links expire after 30 minutes and use URL fragments
  plus a same-origin script to keep tokens out of request URLs, logs and referrers.
- [x] Added digest-only reset challenges, supersession, atomic single-use consumption and
  session-version revocation. Existing UUID-only sessions work until the first reset. Email
  verification status is preserved and password resets return the user to normal login.
- [x] Reused the existing Resend adapter and Celery infrastructure with identifier-only tasks,
  stable reset links/idempotency keys, four persisted attempts and stale/sent-task suppression.
- [x] Verified password reset in Chromium at desktop/mobile widths, including actual CSRF form
  submissions, controlled email-link navigation, old/new password login, session revocation,
  replay rejection and token-free request URLs/referrers. PostgreSQL 17 verified competing
  reset transactions, schema/model agreement and reversible migration with preserved user,
  password and workspace data. All 154 tests, Ruff, strict Pyright and CSS build pass.
- [x] Updated the running local Compose app through migrations `0008_email_webhook` and
  `0009_password_reset`. Verified the visible forgot-password login link and request form
  through Caddy at desktop/mobile widths, healthy readiness and worker task registration.

### In progress

- [ ] Deploy the updated image and migrations to staging and complete live Slack, email and
  webhook connect/verify/test/real-review/disconnect acceptance.
- [ ] Complete forgot-password acceptance using a real staging Resend email link.

### Not started

- [ ] Show/hide password on login and registration, as planned in `docs/ROADMAP.md`.
- [ ] Daily digest.
- [ ] Billing.
- [ ] Production deployment/hardening.
- [ ] DDoS protection before public launch, as planned under Milestone 9 in `docs/ROADMAP.md`.
- [ ] User-editable rating/edit delivery rules when the delivery-settings UI is scheduled.

## Next actions

1. Prepare Railway web, worker and poller roles using `docs/RAILWAY.md`, with poller cron
   `0 17 * * *` UTC. Pause old workers/pollers, apply migrations through `0008_email_webhook`,
   then apply `0009_password_reset` and deploy the same image to all roles before accepting
   new destination connections or password-reset requests.
2. Configure the Slack app callback and complete a live connect/test/review/disconnect pass.
3. Verify an email destination through the configured Resend sender, deliver a test and a real
   review, inspect history and confirm disconnect stops subsequent sends.
4. Connect a controlled public webhook receiver, save the one-time signing secret, verify the
   signature/timestamp/delivery-ID contract and exercise retries plus disconnect.
5. Run `flask --app wsgi:app telegram configure` in the deployed web environment and complete
   the outstanding Telegram review-card opt-in/test/real-review/disable pass.
6. Complete the full live acceptance path using a real Google Play app and destination.
7. Start Milestone 7 — Daily digest.
8. Complete forgot-password staging email-link acceptance and the planned show/hide password
   controls on login and registration before public launch.
9. Complete Milestone 9 DDoS protection before public launch, including upstream mitigation,
   origin restrictions, shared rate limits, monitoring and bounded staging-load acceptance.

## Known assumptions / unresolved decisions

- `ReviewCourier` is a **working name**, not legally cleared and domain availability has not been reserved.
- Public Google OAuth may require Google verification before broad launch.
- Billing default is Lemon Squeezy, but legal/payout availability for the final business jurisdiction must be verified before production.
- Telegram is the first destination and uses one ReviewCourier-owned bot; customers never paste
  bot tokens.
- App Store Connect support is explicitly post-MVP.
- The stale previous checkpoint placed the first `users/workspaces` migration in Milestone 0,
  while `docs/ROADMAP.md` assigns those models to Milestone 1 and the implementation request
  explicitly excluded authentication. The smallest consistent choice was to initialize and
  verify Alembic now, but defer all product tables to Milestone 1.
- Redis server remains on the documented 7.x line. `redis-py` is pinned to 6.4 because the
  Celery 5.6/Kombu Redis transport currently constrains the client to `<6.5`.
- Docker Compose defaults are local-development values. Production uses the same image but
  must set `REVIEWCOURIER_ENV=production` and inject unique database/application secrets plus
  the required email-provider configuration at runtime.
- The test profile uses in-memory SQLite for fast factory/unit tests. PostgreSQL behavior and
  Alembic connectivity are additionally exercised through the real Compose service.
- Email verification uses an eight-digit, 30-minute code with a ten-attempt ceiling. Only an
  HMAC-SHA-256 digest is stored; local/test profiles may show the code, while production queues
  delivery through Resend and never places the code in a browser session.
- Password reset reuses the existing email configuration and requires a working Celery worker.
  Its 30-minute links require JavaScript for fragment-to-form handling. Tokens are derived with
  domain-separated HMAC from a random issue UUID for repeatable delivery without plaintext
  persistence. The migration adds a session version defaulting to zero for existing users.
  Rolling back to the old session loader requires rotating `SECRET_KEY` to retain revocation.
- The Milestone 1 internal admin is intentionally a skeleton. Access is limited to verified
  addresses in `INTERNAL_ADMIN_EMAILS`; a persistent staff-role model can be added when admin
  workflows require one rather than introducing unused authorization machinery now.
- Tailwind is a build-time dependency only. The production image contains compiled static CSS
  and no Node.js runtime.
- Google Play uses one provider connection per workspace. Apps reference that connection and
  remain tenant-scoped with a unique `(workspace_id, provider, package_name)` constraint.
- Google credentials use a versioned AES-256-GCM envelope. The authenticated context includes
  provider-connection ID, workspace ID and provider so ciphertext cannot be moved between
  tenants or records.
- Package verification calls `reviews.list` with `maxResults=1`; an empty list proves access and
  is not treated as an error. App display name temporarily defaults to the package name because
  the reviews endpoint does not provide store metadata.
- Google review country is left unset because `reviews.list` does not provide it. A documented
  tab separator is mapped to title/body, and the most recently modified user comment supplies
  current review content.
- OAuth state and PKCE verifier data are transient Redis data with a ten-minute lifetime;
  PostgreSQL remains the source of provider-connection business state.
- Compose uses separate `backend`, `edge` and `egress` networks. PostgreSQL and Redis remain only
  on the internal backend; web and worker also join egress because OAuth, provider and email
  adapters require outbound HTTPS. No application process publishes a host port directly.
- Poll claims are stored on each app as a random UUID plus a 15-minute expiry. PostgreSQL row
  locking prevents concurrent scheduler claims; task-side token checks reject stale deliveries.
- Successful polling schedules the next run at the configured frequency plus 0–10% jitter capped
  at 15 minutes. Existing and newly verified apps become immediately due.
- Normalized meaningful fields drive SHA-256 content hashes. Provider timestamps and raw payloads
  are retained as observation/debug metadata but do not alone create edit events.
- Validated Google review payloads are retained in JSONB for debugging and future delivery
  snapshots; retention/deletion policy remains a Milestone 9 production-hardening task.
- Cron polling records transient provider errors per app, releases the claim and returns the app
  to its normal persisted schedule in `retrying` health so unrelated apps continue immediately.
- Telegram connect codes contain 144 random bits, expire after 15 minutes, work once and are
  persisted only as HMAC-SHA-256 digests keyed by the application secret.
- Telegram webhooks require the configured Bot API secret header and persist update IDs for replay
  protection. Incoming commands are limited to `/connect CODE` and deep-linked `/start CODE`;
  missing or invalid codes receive sanitized guidance through Telegram's webhook response.
- Destination configuration uses the existing versioned credential encryption keys with
  destination/workspace/type associated data. Disconnect wipes ciphertext and prevents pending
  messages from being sent to a later reconnection.
- Delivery rows are created in the same transaction as review-event persistence. Web actions and
  the cron poller dispatch them with five-minute leases; transient Telegram failures retry up to
  four attempts through Celery with jitter or provider `retry_after` guidance.
- Telegram `sendMessage` has no caller-provided idempotency key. A crash after provider acceptance
  but before the success commit can therefore duplicate a message; durable leases prevent
  concurrent attempts and bound this provider limitation.
- Slack uses one channel-bound incoming webhook per workspace and requests only the
  `incoming-webhook` scope. Reconnecting replaces that workspace's Slack channel because the
  current schema intentionally permits one destination of each type per workspace.
- Slack incoming webhooks do not provide a message ID or caller idempotency key. Successful sends
  store `accepted`; a worker crash after Slack accepts a message but before the database commit can
  duplicate it, with the durable lease limiting the failure window.
- Milestone 5 reuses Resend and its existing credentials. Destination verification codes are
  derived with domain-separated HMAC from a random challenge identifier so retries send the
  same code without storing plaintext codes in PostgreSQL or broker arguments. Only the code
  digest is persisted. Provider idempotency expires after 24 hours, so very late recovery can
  duplicate an email.
- Generic webhook signing secrets contain 256 random bits and are shown once. Receivers must
  verify signatures, enforce a timestamp window and deduplicate delivery IDs. Delivery remains
  at-least-once across a crash after remote acceptance and before the success commit.
- Migration `0008_email_webhook` rollback removes email/webhook destinations and associated
  challenges/rules/delivery history. Existing Slack/Telegram destinations remain representable.
- Review cards are an opt-in setting on each Telegram destination and default off after migration.
  Slack incoming webhooks remain text-only because they cannot accept binary file uploads.
- Rendering is transient in the delivery worker: generated images are never stored. A Redis lock
  admits one Chromium render at a time, expires after 60 seconds and waits at most three seconds;
  failure at any point preserves delivery by sending the existing bounded text instead.

## Blockers

Staging/live provider acceptance, including real password-reset email links, is pending.
It requires the configured provider credentials
and a controlled webhook receiver. Validation used controlled provider boundaries, PostgreSQL
17, Chromium and the production image. Hosted GitHub Actions and real-domain TLS issuance
remain deployment checks.
