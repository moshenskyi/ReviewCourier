# PROGRESS.md — Session checkpoint

> This is the canonical resume point for a new AI-agent session.
> Update it at the end of every substantial implementation session.
> Completed prior milestones and dated session logs live in `WORK_HISTORY.md`.

Last updated: **2026-09-27**

## Current status

**Phase:** Implementation  
**Current milestone:** Milestone 5 — Slack + Email + Webhook

**Code status:** Slack OAuth and durable Slack delivery are complete in code. Verified destination
email and the signed generic webhook remain. All implementation changes remain uncommitted in the
working tree for user review.

### Completed

- [x] Least-privilege Slack OAuth requests only `incoming-webhook`, uses a ten-minute Redis-backed
  state, derives the exact callback from `PUBLIC_BASE_URL` and lets Slack select the target channel.
- [x] Slack OAuth grants are schema/scope validated; channel-bound webhook URLs are encrypted with
  destination/workspace/type-bound AES-GCM associated data and never returned to the browser.
- [x] Slack test and real-review messages use the existing durable delivery lease/retry pipeline;
  revoked hooks move to needs-attention, transient/429 failures retry, and untrusted Slack control
  characters are escaped to prevent review-supplied mentions or links.
- [x] Tenant-scoped Slack reconnect, send-test and disconnect UI/routes are integrated with default
  per-app rules, delivery history and secret deletion/cancellation on disconnect.
- [x] Reversible `0006_slack_destination` migration passed upgrade, downgrade to
  `0005_cron_polling` and re-upgrade against PostgreSQL 17.
- [x] Slack slice quality/security gates pass: Ruff, strict Pyright, 67 tests, pip-audit, npm audit,
  full-history Gitleaks and a Python 3.13 production image build.
- [x] Fixed the live Slack OAuth callback token exchange for Authlib: the callback now reuses the
  redirect URI restored from cached OAuth state instead of passing it twice and raising `TypeError`.
  The focused Slack suite, Ruff and strict Pyright pass on Python 3.13.

### In progress

- [ ] Milestone 5: verified email destination, then signed generic webhook with SSRF controls.

### Not started

- [ ] Review-card renderer.
- [ ] Daily digest.
- [ ] Billing.
- [ ] Production deployment/hardening.

## Next actions

1. Deploy the Slack OAuth callback fix to staging and complete a fresh connect/test/disconnect pass.
2. Implement verified email destinations on the existing durable delivery pipeline.
3. Implement signed generic webhooks with DNS/IP validation, rebinding protection, strict HTTPS
   timeouts, response limits and redirects disabled.
4. Create the Railway web, worker and poller services described in `docs/RAILWAY.md`, apply
   migration `0006_slack_destination`, and set the poller cron schedule to `0 17 * * *` UTC.
5. Configure the Slack app with the production callback, add `SLACK_CLIENT_ID` and
   `SLACK_CLIENT_SECRET`, and complete a live connect/test/disconnect acceptance pass.
6. Run `flask --app wsgi:app telegram configure` in each deployed Web environment and complete
   the live private-chat/group connection acceptance test.
7. Complete the live acceptance path against a real Google Play app and destination when both
   provider credentials are available.
8. Add user-editable rating/edit delivery rules when the delivery-settings UI is scheduled.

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

## Blockers

None for the implemented Slack slice. Verified email and generic webhook are unfinished Milestone
5 work, not blockers.

Local verification limitations:

- The available disposable host test environment uses Python 3.12 while the project targets
  Python 3.13. Ruff, strict Pyright and all tests passed there, and the production application
  built successfully on the required Python 3.13 Linux image.
- The GitHub Actions workflow was validated structurally but cannot be executed locally as a
  hosted GitHub run.
- Local Caddy startup was verified over HTTP. Real-domain certificate issuance/TLS was not
  applicable without a production hostname.
- Production email delivery was not sent because no live Resend credentials/domain were placed
  in the local environment; its adapter and Celery registration are covered structurally, while
  a real provider smoke test remains a deployment task.
- No real Google OAuth consent or Google Play API call can be verified locally without a Google
  Cloud OAuth client, a Play Console account and access to a real package. Provider boundaries
  are covered with controlled HTTP/OAuth test doubles.
- Polling was verified against controlled paginated Google responses and through the real
  PostgreSQL/Redis/Celery boundaries, but no real review was fetched for the same credential
  limitation.
- No live Telegram bot token/chat was available, so webhook binding and message delivery were
  verified with authenticated HTTP fixtures, application/task boundaries and the PostgreSQL
  migration lifecycle rather than sending a production Telegram message.
- No live Slack app credentials/workspace were available. OAuth, encrypted grant persistence,
  channel-bound delivery and failure behavior were verified with controlled OAuth/HTTP doubles;
  the real connect/test/disconnect pass remains a deployment task.
- Recovery inspection found the previous session's final combined verification command had no
  recoverable completion result. Its earlier durable checkpoint reported Ruff and Pyright clean
  with 27 tests passing, but additional tests were added afterward; the full 30-test suite and all other
  gates were rerun successfully during recovery.
- The first recovered production-image build exposed a missing explicit `requests` dependency
  required by Authlib's Flask integration. The runtime and lock files now pin `requests`,
  `charset-normalizer`, `urllib3` and Authlib's `joserfc` dependency; no architecture decision
  changed.
