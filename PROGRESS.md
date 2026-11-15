# PROGRESS.md — Session checkpoint

> This is the canonical resume point for a new AI-agent session.
> Update it at the end of every substantial implementation session.
> Completed prior milestones and dated session logs live in `WORK_HISTORY.md`.

Last updated: **2026-11-15**

## Current status

**Phase:** Implementation  
**Current milestone:** Milestone 6 — Review-card rendering (accepted 2026-11-15)

**Next milestone:** Milestone 7 — Destination templates (planned for the current release)

**Code status:** Milestone 6 is accepted on staging. Telegram automatically attempts
caption-free, adaptive-height cards for existing and new destinations. Complete event-snapshot
content, edited-review labels/dates, bounded text fallback and durable presentation outcomes are
covered by tests. User-supplied phone screenshots confirm receipt of the updated caption-free
test card in the connected Nazarii chat, and the user confirms phone readability. The matching
history row shows Delivered, Review card and one attempt at 16:26 UTC. Additional user-supplied
Telegram screenshots show the new-review card, edited-review card and marked long-text excerpt.
Read-only staging checks matched all three to Delivered rows with one attempt each at
17:58 UTC, the expected card/card/text-fallback outcomes and `content_too_large` fallback reason.
The full 6,526-character fallback review and its event snapshot remain stored.

Milestone 5 and forgot-password implementation remain complete. Their live/staging checks are
carried forward below. Staging is verified at `0010_card_delivery_outcomes`. The local Compose
database was last verified through `0009_password_reset`; apply `0010_card_delivery_outcomes`
there and in any other environment before running the updated app.

Release scope includes Slack and email notification templates and a documented webhook payload,
followed by live validation of the individual-review delivery path. Milestone 7 — Destination
templates is planned in `docs/ROADMAP.md` as the next implementation slice after accepted
Milestone 6. Daily digest is deferred until after the first release.

### Completed

- [x] Made Telegram cards automatic for connect confirmations, dashboard tests and individual new/
  edited reviews, including existing destinations whose legacy card setting is false. Removed
  the settings route/control and retained the old column/value for rollback compatibility.
- [x] Preserved complete title/body and available metadata in escaped, bounded card DTOs built
  from event snapshots. Edited cards show “Edited review” with the snapshot's latest provider
  change date, falling back to the event observation date, displayed in UTC.
- [x] Replaced fixed-height clipping with a consistent 1200px width, readable typography and
  adaptive height capped at 2400px. Preserved multiline content, long-word wrapping, CJK,
  right-to-left text and emoji. Browser JavaScript/service workers and outbound requests are
  disabled. PNGs remain transient worker memory.
- [x] Added bounded PNG structure/CRC/dimension/decompression validation. Renderer capacity,
  Redis/browser failures, invalid images, oversized content and explicit Telegram image-format/
  size rejection produce one plain-text fallback with an allowlisted reason. Oversized text
  carries a visible excerpt marker within 4096 UTF-16 code units, preserving stored content.
- [x] Persisted card/text-fallback decisions before sending. Text fallback survives task retry
  and lease recovery, with delivered status and sanitized reasons shown in workspace history.
  Telegram rate/access/network failures retain bounded retry/needs-attention behavior.
- [x] Serialized Telegram task preparation and checked active state, retry availability, lease
  expiry and persisted attempt limits. Duplicate in-flight tasks and disconnected/stale claims
  are suppressed. Telegram tasks have 40s soft/45s hard deadlines below the minimum 60s render
  lease. Reused the attempt guard for the existing email/webhook preparation path.
- [x] Verified production Chromium multilingual/full-text rendering, dimensions, injection escaping,
  overflow fallback and real Redis concurrency exclusion. PostgreSQL 17 verified reversible
  `0010_card_delivery_outcomes`, model agreement, preserved users/destinations/delivery status/
  legacy preferences on rollback, and competing-session duplicate suppression.
- [x] Covered polling-to-card new/edited snapshots, one-message fallback, explicit image rejection,
  retry persistence, duplicate suppression and worker loss after Telegram acceptance. The latter
  confirms the remaining at-least-once duplicate window described below.

- [x] All 180 tests, Ruff format/lint, strict Pyright, CSS build and Compose validation pass.
  Built the production image and verified authenticated destination/history UI at desktop and
  mobile widths without page overflow.
- [x] Inspected user-supplied Telegram phone screenshots showing the updated test card received
  as one image with an empty caption and complete sample review/metadata in the expanded image.
- [x] User confirmed that the received review card is readable on their phone.
- [x] Matched the live Telegram card to the Nazarii delivery-history row showing Delivered,
  Review card and one attempt at 16:26 UTC, completing the live test-notification check.
- [x] Fixed misleading Waiting details on terminal Filtered rows. Email verification skipped
  after confirmation now explains that reason, and rule-filtered messages say Skipped by
  delivery rules. Regression coverage checks both filtered shapes and the queued Waiting label.
  All 182 tests, the focused Ruff checks and strict Pyright pass. This history wording fix is
  local and awaits deployment.
- [x] Prepared `/tmp/reviewcourier-m6-live-check.py` for user-run staging acceptance. It queues
  three Telegram-only Celery deliveries to Nazarii in Dev Notes Lab using two clearly labeled
  synthetic review records. It exercises new/edited event snapshots and oversized-content text
  fallback. A local isolated self-check passed with real production Chromium/Redis and simulated
  Telegram responses, including destination scoping and rejection of a different public base URL.
- [x] Accepted live new-review, edited-review and forced-text-fallback delivery for
  `com.dnl.underthedeck` in the Nazarii chat. User screenshots confirm both caption-free cards,
  the edited label/date and one marked text excerpt. Staging rows are Delivered with one attempt
  each: new `e86e9d25-6628-478f-b020-afefcb5e52a7`, edited
  `47776057-b65a-4089-bc46-9b768d14b2d6`, fallback
  `34ea2db4-910e-492d-a03c-d02cc8e43c0f`. The fallback records `content_too_large` and retains
  the complete 6,526-character review and event snapshot. Staging schema is at migration `0010`.
- [x] Re-ran the focused rendering, Telegram and email/webhook regression checks after live
  acceptance: all 70 tests pass. The earlier full 182-test, lint/type and production-runtime
  results remain applicable to the unchanged product code.

### In progress

- [ ] Complete live staging Slack, email and webhook connect/verify/test/real-review/disconnect
  acceptance.
- [ ] Complete forgot-password acceptance using a real staging Resend email link.

### Not started

- [ ] Current-release Slack structured notification template with a plain-text fallback.
- [ ] Current-release responsive HTML review email with an equivalent plain-text alternative.
- [ ] Current-release webhook payload examples and receiver guidance, verified against emitted JSON.
- [ ] Show/hide password on login and registration, as planned in `docs/ROADMAP.md`.
- [ ] Daily digest — deferred until after the first release.
- [ ] Billing.
- [ ] Production deployment/hardening.
- [ ] DDoS protection before public launch, as planned under Milestone 9 in `docs/ROADMAP.md`.
- [ ] User-editable rating/edit delivery rules when the delivery-settings UI is scheduled.

## Next actions

1. Deploy the local Filtered-history wording fix with the next image. Keep web, worker and
   poller roles on the same version. Staging already has `0010_card_delivery_outcomes`; apply it
   to the local Compose database and any remaining deployment environments before using the
   updated app. Rollback removes only the new presentation/fallback metadata and restores the
   prior runtime's stored opt-in values.
2. Implement Milestone 7 — Destination templates in `docs/ROADMAP.md`. Start with
   Slack structured messages, then HTML/plain-text email, followed by verified webhook examples
   and receiver guidance. Cover test, new-review and edited-review notifications with focused tests.
3. Complete the first full live Google Play acceptance path. The accepted Milestone 6 batch
   used synthetic review records and does not close the separate live provider-polling check.
4. Complete carried-forward Milestone 5 staging Slack/email/webhook acceptance with the new
   templates and documented webhook format, plus real Resend password-reset email-link
   acceptance. Follow `docs/RAILWAY.md` for deployment and the daily
   poller cron `0 17 * * *` UTC.
5. Resolve release-blocking issues in the existing features. Resume daily digest work after the
   first release.
6. Complete planned show/hide password controls and Milestone 9 DDoS protection before public launch.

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
- Telegram `sendMessage` and `sendPhoto` have no caller-provided idempotency key. A crash after provider acceptance
  but before the success commit can therefore duplicate a message; durable leases prevent
  concurrent attempts and bound this provider limitation.
- Slack uses one channel-bound incoming webhook per workspace and requests only the
  `incoming-webhook` scope. Reconnecting replaces that workspace's Slack channel because the
  current schema intentionally permits one destination of each type per workspace.
- The current release now includes structured Slack notification templates, responsive HTML
  review emails with plain-text alternatives, and verified documentation/examples of the
  existing signed webhook JSON format. Milestone 7 is planned after accepted Milestone 6
  and before final live acceptance for those destinations.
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
- Telegram cards are automatic and caption-free. The legacy `review_card_enabled` column is
  ignored by this runtime and retained unchanged for rollback compatibility. Historical delivery
  presentation stays unknown. New outcomes are persisted by `0010_card_delivery_outcomes`.
- Rendering is transient worker work. A Redis lock admits one Chromium render, defaults to a
  60-second lease and waits at most three seconds. Lock configuration now requires 60–300 seconds
  so the lease exceeds the Telegram task's 45-second hard deadline. Renderer input and output
  dimensions, compressed PNG bytes and decompressed scanlines are bounded.
- Images are 1200px wide and at most 2400px tall. Longer content uses one marked text excerpt
  within 4096 UTF-16 code units. Complete review/event snapshots remain stored. Image-only messages
  reduce searchability and screen-reader access, as documented in `docs/UX.md`.
- Full review text is stored in PostgreSQL, but the dashboard currently provides delivery history
  without a full-review detail page. The excerpt footer's storage statement is accurate, while
  user-facing access to that retained content remains a follow-up outside Milestone 6.
- For the one-off Railway acceptance script, use `rtk proxy npx --yes @railway/cli@latest ssh`
  so redirected stdin reaches Python. Use the linked staging project or its UUID, select
  `--service ReviewCourier`, and pass `--package com.dnl.underthedeck` after `python -` when the
  workspace has multiple apps. The non-proxy `rtk npx` command silently dropped stdin in the
  verified runtime. Each successful script run creates a fresh three-notification batch.
- Text fallback reasons are an allowlist of renderer busy/unavailable, rendering failure, content
  too large, invalid image and explicit image rejection. The selected fallback persists before
  sending so a retry cannot repeatedly upload an already rejected image. Uncertain network or
  provider failures continue through the normal retry path.
- Telegram acceptance followed by worker loss before success persistence can duplicate a card or
  fallback. The recovery test demonstrates this provider idempotency limitation. Durable leases,
  serialized preparation and four persisted attempts bound concurrency and retry behavior.
- Google's API documents no maximum review-text length. The adapter's existing 10,000-character
  input bound and renderer's pixel-height cap govern overflow. Slack output sizing remains a
  separate implementation finding from the earlier design review.

## Blockers

Milestone 6 acceptance is complete. Milestone 7 — Destination templates is planned and awaits
implementation. Remaining release checks are live Google Play
polling, Milestone 5 Slack/email/webhook acceptance and real password-reset email links. They require
configured provider credentials and a controlled webhook receiver. Existing validation used
controlled provider boundaries, PostgreSQL 17, Chromium and the production image. Hosted GitHub
Actions and real-domain TLS issuance remain deployment checks.
