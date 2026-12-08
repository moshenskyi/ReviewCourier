# PROGRESS.md — Session checkpoint

> This is the canonical resume point for a new AI-agent session.
> Update it at the end of every substantial implementation session.
> Completed prior milestones and dated session logs live in `WORK_HISTORY.md`.

Last updated: **2026-12-08**

## Current status

**Phase:** Implementation  
**Current milestone:** Milestone 7 — Destination templates (staging acceptance in progress)

**Next milestone:** Milestone 8 — Billing (after release acceptance)

**Code status:** Milestone 7 implementation includes native Slack review cards with a rating-colored
border, bold app/title, gold stars and compact metadata, plus an escaped fallback. Email sends a responsive HTML review template plus
an equivalent full plain-text alternative through Resend. New/edited notifications use stored
event snapshots; dashboard tests are clearly labelled samples. The unchanged signed webhook
format has complete examples and tested receiver guidance in `docs/WEBHOOKS.md`.

All **240 tests**, Ruff format/lint and strict Pyright pass. Production Chromium rendered test and
edited emails at 375px and 1280px; visual inspection and long-word/multilingual/malicious-content
checks found no horizontal overflow or active scripts. Provider API contracts were verified using
current official Slack and Resend documentation through Context7. No new dependency, migration or
configuration is required. Slack and email test/new/edited messages have been sent to the user's
confirmed staging targets through bounded temporary Celery workers. Actual Slack and Gmail desktop
views and matching Delivered history rows were inspected. The initial Slack rendering collapsed
line breaks, which was corrected and rechecked live. The user then requested a more visual Slack
layout. The styled cards are deployed and were visually verified in Slack with matching Delivered rows.
Gmail received all three emails, placing the new-review formatting-safety sample in Spam.
Webhook live acceptance remains pending because the user has no receiver yet.

Milestone 6 remains accepted on staging; its completed checklist is archived in `WORK_HISTORY.md`.
Milestone 5 and forgot-password live checks carry forward below. Staging was last verified at
`0010_card_delivery_outcomes`; the local Compose database was last verified through `0009`.
Apply the existing `0010` migration wherever still missing before deploying the current runtime.
Daily digest stays deferred until after the first release.

Separate MCP slice: direct Google Play tools are implemented as a local trusted-operator stdio
CLI (`flask --app wsgi:app google-play-mcp --workspace UUID`). It reuses encrypted workspace
credentials and token refresh, reads Google directly without accessing stored review/event/delivery
data, supports bounded rating-filtered pagination with signed continuations, and requires exact
public-reply approval on the controlling terminal. No HTTP endpoint, dependency or migration was
added. See `docs/GOOGLE_PLAY_MCP.md` for the operator trust boundary, setup and live acceptance.

### Completed

- [x] Implemented MCP-001's four direct Google Play tools, including get/reply adapter contracts,
  developer-reply metadata, strict inputs, source coverage, partial-error results, resumable
  pagination without discarded matches and process-local request budgets. Replies require a
  fresh terminal challenge for the exact package/review/text; connection changes during approval
  suppress publication, and ambiguous writes are never automatically retried.
- [x] Added 37 fixture-backed MCP/adapter checks covering rating filters, continuation context,
  authorization/credential isolation, full text/optional metadata, empty sources, refresh/revocation,
  provider failures, SQL capture proving no review/event/delivery access, real pseudo-terminal
  approval and stdio/Flask CLI client smoke tests. All 240 tests, Ruff format/lint and strict
  Pyright (`--pythonpath .venv/bin/python`) pass.
- [x] Verified Google's list/get/reply methods, scope, permission enum names, pagination and reply
  constraints through its official discovery document (revision 20261117), plus MCP stdio/lifecycle/
  tool contracts through the official specification, using the GitHub connector. Context7/npm and
  direct Google-site requests failed DNS. Exact provider quotas/history-window guidance and live
  Google/desktop-client acceptance remain pending. No live public reply was sent.

- [x] Updated the CI/development `filelock` lock pin from 4.2.1 to 4.3.0, the fixed
  version listed for all 30 advisories in the failing PR audit. Local metadata confirms the
  CacheControl file-cache requirement permits 4.3.0. Online audit/install verification remains
  blocked by PyPI DNS resolution; rerun the PR quality job to confirm the audit passes.

- [x] Added native Slack review cards with a rating-colored border, bold app/title, gold stars
  plus a numeric rating, secondary UTC date/version/language metadata and new/edited/test labels.
  Literal content stays within 3000 UTF-16 units, context within 2000 and fallback within 4000.
  Visible excerpts preserve complete stored content. Literal rich-text elements and an escaped
  fallback prevent injected mentions/links while preserving paragraphs and line breaks.
- [x] Added full HTML/plain-text review and sample emails through the existing Resend adapter.
  Subjects identify the app and notification type and normalize app-name whitespace. Fixed Jinja
  autoescaping, multiline text, readable typography and a fluid 600px table layout preserve content
  safely on phone/desktop. Verification and password-reset formats are preserved.
- [x] Reused the shared persisted attempt/lease/state guard for Slack, suppressing concurrent
  duplicate tasks, expired claims and early retries, and enforcing four attempts. Covered retry
  payload stability, lease recovery, disconnect and matching Delivered history outcomes.
- [x] Documented complete current-release webhook new/edited/test JSON examples, optional fields,
  identifier semantics, raw-body HMAC verification, a five-minute timestamp window, durable receiver
  deduplication and bounded retries. Tests compare examples against actual polled payloads, execute
  the verification snippet, and check stable delivery IDs with fresh retry signatures.
- [x] Exercised queued new and edited snapshots for all three destinations through polling and
  delivery tasks, retaining both revisions before sending. Covered missing metadata, long text,
  multiline/emoji/multilingual content and malicious formatting/HTML. Existing tenant/auth/CSRF,
  encryption and provider-error tests pass.
- [x] Exercised all three authenticated dashboard Test buttons through the scheduler and delivery
  tasks with controlled provider/broker boundaries, checking queued feedback and Delivered history.
- [x] Passed all 203 tests, Ruff format/lint and strict Pyright. Inspected production Chromium
  email screenshots at 375px/1280px and verified long-content wrapping and escaped script text.
  Preview artifacts are local temporary files in `/private/tmp/reviewcourier-m7`.
- [x] Archived the previous Completed list in `WORK_HISTORY.md` and documented the Resend
  template-rollout/idempotency caveat in `docs/INTEGRATIONS.md`.

- [x] Deployed from the local working tree to Railway staging and verified fingerprints for all
  seven changed runtime files and schema `0010`. The initial six Slack/email notifications and
  three multiline Slack rechecks each completed with one attempt. Confirmed the exact Slack
  channel `C0C4NTP7ZK8` and email `moshenskyi.nazariy@gmail.com` before creating scoped deliveries.
  Three clearly labelled synthetic reviews remain in staging after the final styled-card check.
  Only the confirmed Slack/email destinations received these acceptance batches.
- [x] Inspected Gmail test/new/edited emails and matching dashboard history. The test and edited
  emails arrived in Inbox. Gmail put the new-review safety sample in Spam with its generic
  similar-to-spam explanation. The staging sender is `onboarding@resend.dev`.

- [x] Deployed styled Slack cards to staging deployment `a20416f5-0dba-4fa6-b3c4-aab7377a824b`.
  Verified fingerprints for all seven runtime files, public readiness `200`, and actual Slack
  rendering of the rating-colored border, bold app/title, stars, compact metadata and preserved
  literal multiline content. Final test/new/edited rows are Delivered with one attempt each at
  19:22 UTC. Temporary workers were stopped after their batches.
  Latest edited-card message: https://reviewcouriertest.slack.com/archives/C0C4NTP7ZK8/p1794770541894579

### In progress

- [ ] Complete the documented read-only live Google Play MCP/client smoke test and recheck exact
  Google quota/history-window guidance when outbound documentation access works.

- [ ] Complete live staging Slack, email and webhook connect/verify/test/real-review/disconnect
  acceptance.
- [ ] Complete forgot-password acceptance using a real staging Resend email link.

### Not started

- [ ] Show/hide password on login and registration, as planned in `docs/ROADMAP.md`.
- [ ] Daily digest — deferred until after the first release.
- [ ] Billing.
- [ ] Production deployment/hardening.
- [ ] DDoS protection before public launch, as planned under Milestone 9 in `docs/ROADMAP.md`.
- [ ] User-editable rating/edit delivery rules when the delivery-settings UI is scheduled.

## Next actions

MCP follow-up: run the read-only smoke path in `docs/GOOGLE_PLAY_MCP.md` with an authorized
local operator environment and the intended MCP client. Recheck exact quota/history-window
Google guidance when direct documentation access is restored. The implementation uses local
stdio with existing encrypted credentials; there is no hosted MCP endpoint. GitHub issue
publication is still outside this local implementation session.

1. Obtain phone readability feedback for the styled Slack card and email. The latest Slack
   test/new/edited cards were sent at 19:22 UTC and verified on desktop. The user found the earlier
   literal layout too plain, prompting the native card presentation.
2. Complete live webhook acceptance when a controlled public HTTPS receiver becomes available.
   Follow `docs/WEBHOOKS.md` for HMAC/timestamp verification and durable receiver deduplication.
3. Complete outstanding live connect/verify/disconnect checks and the first full live Google Play
   polling path. Current template acceptance uses clearly labelled synthetic reviews.
4. Provision the documented persistent worker/poller deployment roles before ongoing staging or
   release delivery. The Railway project currently exposes Web, Postgres and Redis only. This
   session uses bounded, dedicated-queue Celery workers and stops each after acceptance.
5. Commit/review the working branch before relying on GitHub auto-deploys to retain these changes.
   The staging CLI deployment uses the tested local source. No Milestone 7 migration is needed.
   Apply the existing `0010` migration wherever still missing. Check pending Resend attempts when
   rolling out template changes because keys are bound to bodies for 24 hours.
6. Complete real Resend password-reset acceptance, planned show/hide password controls and
   Milestone 9 protection before public launch. The poller schedule remains `0 17 * * *` UTC.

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
- Milestone 7 templates require no schema/configuration changes. Slack sends native cards with
  bounded excerpts where needed. Email retains full snapshot content in both alternatives.
  Review dates use provider-created/updated time, with observation time as fallback. Edited dates
  use the snapshot's provider-updated time or observation time, in UTC.
- Resend binds each idempotency key to a body for 24 hours. Check pending prior-version attempts
  during rollout and inspect ambiguous old sends to avoid changed-body `409` errors or duplicate email.
  App display names are live metadata; renaming an app during a retry can also change its body.
- The user confirmed Slack channel `C0C4NTP7ZK8` and email `moshenskyi.nazariy@gmail.com` for
  live sends. A public HTTPS webhook receiver is not available yet. Desktop receipt is verified,
  while phone acceptance remains open. The new-review email sample reached Gmail Spam.
- Staging has no persistent Celery worker or cron poller service. Dedicated bounded workers are
  sufficient for this acceptance batch. Ongoing queued deliveries need the documented deployment
  roles. This is an infrastructure follow-up, with no new service created by this session.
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
  input bound and renderer's pixel-height cap govern Telegram overflow. Slack now has independent
  bounded section/fallback excerpts; webhook JSON remains capped at 128 KiB.

## Blockers

MCP automated acceptance passes. Live Google/desktop-client acceptance remains unverified.
Context7/npm and direct Google documentation DNS failed; official discovery/specification sources
were reachable through GitHub, but exact provider quota/history-window guidance remains unchecked.

Milestone 7 code and automated/runtime checks pass. Styled Slack cards and email receipt are
verified on staging and desktop. Live webhook acceptance is blocked on a receiver, which the user
says is unavailable.
Phone readability, live connect/verify/disconnect, Google Play polling and password-reset email
links remain acceptance checks. Staging has no persistent worker/poller roles, so delivery batches
use temporary scoped workers. Gmail classified the new-review safety sample as Spam. Hosted CI
and real-domain TLS remain deployment checks.
