# PROGRESS.md — Session checkpoint

> This is the canonical resume point for a new AI-agent session.
> Update it at the end of every substantial implementation session.

Last updated: **2026-09-11**

## Current status

**Phase:** Implementation  
**Current milestone:** Milestone 4 — First destination complete

**Code status:** Telegram completes the coded end-to-end path, and production polling has been
migrated from Celery Beat to a finite Railway cron command. The Milestone 2–4 and cron-migration
changes remain uncommitted in the working tree for user review.

### Completed

- [x] Product concept defined.
- [x] Working product name changed from `ReviewRelay` to `ReviewCourier`.
- [x] Core MVP scope defined.
- [x] Modular-monolith architecture selected.
- [x] Google Play polling model selected.
- [x] Slack / Discord / Telegram / Email / Generic Webhook destinations planned.
- [x] HTML/CSS + Playwright review-card rendering selected.
- [x] Initial billing model and admin requirements defined.
- [x] Security baseline defined.
- [x] Tech stack pinned at architecture level.
- [x] Documentation split into task-focused files.
- [x] Flask application factory with local, test and production configuration profiles.
- [x] Production configuration requires explicit database, Redis and application secrets.
- [x] SQLAlchemy 2.x and a PostgreSQL-backed Alembic environment.
- [x] Redis client extension and Celery application with Flask application context.
- [x] Celery worker process role (the initial Beat role was later removed for Railway cron).
- [x] Dependency-free `/health/live` and PostgreSQL/Redis-backed `/health/ready` endpoints.
- [x] Default browser security headers and sanitized readiness failure responses.
- [x] Python 3.13 project metadata plus fully pinned runtime/development lock files.
- [x] Ruff, strict Pyright, pytest and pip-audit configuration.
- [x] Gitleaks configuration and Dependabot configuration.
- [x] Basic GitHub Actions CI for quality, security, Compose validation and image build.
- [x] Multi-stage, non-root production Docker image.
- [x] Docker Compose services for web, worker, beat, PostgreSQL 17, Redis 7 and Caddy.
- [x] Private backend network keeps PostgreSQL and Redis off host/public ports.
- [x] Alembic connectivity and reversible migration lifecycle verified against PostgreSQL.
- [x] Celery task dispatch and worker execution verified through Redis.
- [x] Full Compose startup and health routing through Caddy verified.
- [x] Local-development and public-repository safety instructions documented.
- [x] User, workspace and workspace-membership models with UUID keys and explicit owner/member roles.
- [x] Reversible PostgreSQL migration for users, workspaces, memberships and email-verification challenges.
- [x] Transactional signup creates exactly one user, initial workspace and owner membership.
- [x] Case-insensitive normalized email identity and Argon2id password hashing with generic login failures.
- [x] Login, logout, email verification and verification-code resend browser flows.
- [x] Hashed, expiring, attempt-limited verification codes; local-only display and asynchronous production email delivery through Celery.
- [x] CSRF protection, Redis-backed auth rate limits, secure production cookies and session rotation on authentication transitions.
- [x] Verified-only dashboard shell with Apps, Destinations, Deliveries, Billing and Settings navigation placeholders.
- [x] Tenant-scoped workspace lookup with an explicit cross-workspace isolation test.
- [x] Verified-email internal admin skeleton backed by a configuration allowlist and aggregate account counts.
- [x] Tailwind CSS build pinned through npm, compiled during the Docker multi-stage build and checked in CI.
- [x] Milestone 1 auth, authorization, security and admin coverage (17 tests total).
- [x] Google OAuth web-server flow with offline access, consent, PKCE S256 and Redis-backed
  ten-minute state storage.
- [x] Exact Google OAuth callback construction from `PUBLIC_BASE_URL` and verified Google
  identity/scope validation.
- [x] Versioned AES-GCM credential encryption with workspace/connection/provider-bound
  associated data and production key configuration validation.
- [x] Tenant-scoped Google Play provider-connection and mobile-app models plus a reversible
  `0002_google_play` Alembic migration.
- [x] Connect, reconnect and disconnect services, including safe refresh-token preservation,
  best-effort token revocation and credential deletion on disconnect.
- [x] Verified-only dashboard routes and UI for connecting Google, adding/verifying a package,
  listing connected apps and disconnecting the provider.
- [x] Google Play `reviews.list` adapter with explicit timeouts, bearer authentication, token
  pagination, response validation and stable sanitized provider errors.
- [x] Provider-independent `NormalizedReview` mapping for Google review payloads.
- [x] Unit/integration tests added for encryption context binding, provider validation, token
  refresh, account switching, adapter errors/pagination, normalization, browser flow and tenant
  isolation (30 tests collected in the current tree).
- [x] Google Play local setup and implemented integration/security decisions documented.
- [x] Recovered Milestone 2 code passes Ruff formatting/lint, strict Pyright and all 30 pytest
  tests on Python 3.13.
- [x] Recovered Milestone 2 dependency and secret checks pass: npm audit reports zero
  vulnerabilities, pip-audit reports no known vulnerabilities and full-history Gitleaks reports
  no leaks.
- [x] Production dependency closure verified: Authlib's Flask integration dependency on
  `requests` and its transitive packages are explicitly pinned, and the import works in the
  Python 3.13 runtime image.
- [x] Milestone 2 production image builds, and migration `0002_google_play` passes upgrade,
  downgrade to `0001_users_workspaces` and re-upgrade against PostgreSQL 17.
- [x] Full Milestone 2 Compose startup verified for web, worker, beat, PostgreSQL, Redis and
  Caddy; live/readiness health routes and the signup page return successfully through Caddy.
- [x] Fixed manual Google OAuth's Compose 502: web and worker have explicit outbound networking
  while PostgreSQL/Redis remain private, and transient Google discovery failures return a
  sanitized dashboard error. Live outbound HTTPS to Google's discovery endpoint was verified.
- [x] Initial minute-based Celery Beat due-app scheduler with PostgreSQL `FOR UPDATE SKIP LOCKED` claims,
  random durable lease tokens and expiry-based crash recovery.
- [x] Broker dispatch failures release claims immediately; stale/redelivered task leases perform
  no provider request.
- [x] Review and notification-event persistence with tenant-linked foreign keys, JSONB provider
  snapshots, review uniqueness and revision-specific event idempotency.
- [x] Meaningful normalized content hashing deduplicates unchanged reviews and detects edits while
  ignoring timestamp-only/raw-payload-only changes.
- [x] Paginated Google Play polling, background OAuth refresh and no database transaction held
  during provider requests.
- [x] Transient failures retry four times with exponential backoff and jitter; durable leases are
  extended across retries and safely released after exhaustion.
- [x] Healthy, retrying and needs-attention app/connection states with sanitized persisted errors
  and visible dashboard status.
- [x] Reversible `0003_polling` migration verified through upgrade, downgrade and re-upgrade on
  PostgreSQL 17.
- [x] Milestone 3 production image and full Compose stack verified; worker registered both polling
  tasks, accepted a live scheduler task through Redis, and web readiness remained healthy.
- [x] Milestone 3 quality/security gates pass: Ruff, strict Pyright, 34 tests, pip-audit, npm audit
  and full-history Gitleaks.
- [x] Fixed Gitleaks pull-request CI authorization by granting its job read-only PR metadata
  access, and migrated the action to its Node 24-compatible v3 release.
- [x] Allowlisted the exact Google Play pagination call that Gitleaks' generic API-key rule
  misclassified; the line forwards runtime variables and contains no credential literal.
- [x] Disabled optional Gitleaks PR comments so the read-only scanner reports through the job
  summary and SARIF artifact without producing a write-permission warning.
- [x] Configured scheduled Dependabot version-update PRs for every ecosystem to target `develop`.
- [x] Prevented incompatible `redis-py>=6.5` Dependabot updates while Celery 5.6 constrains its
  Redis transport below 6.5.
- [x] Restored the documented Python 3.13 runtime after an unsupported 3.14 image update and
  constrained package metadata and Docker Dependabot updates to the 3.13 line.
- [x] Corrected connected-state UI copy and made the overview render its tenant-scoped connected
  app cards instead of showing an unconditional empty state.
- [x] One platform-owned Telegram bot with 15-minute, high-entropy, single-use workspace connect
  codes and private-chat/group deep links.
- [x] Authenticated Telegram webhook ingestion using the Bot API secret header, Pydantic boundary
  validation and durable update-ID replay protection.
- [x] Tenant-scoped Telegram destination connection, reconnect and disconnect flows; encrypted
  chat configuration is context-bound with AES-GCM and erased on disconnect.
- [x] Default per-app destination rules for all ratings and new/edited reviews, including rules
  for apps connected after Telegram.
- [x] Transactional review-event-to-delivery creation with unique event/destination idempotency,
  durable queued/retrying/sending/delivered/failed/filtered states and lease-based crash recovery.
- [x] Telegram `sendMessage` adapter with explicit timeouts, stable error mapping, rate-limit
  retry handling, plain-text injection safety, bounded text and disabled link previews.
- [x] Asynchronous connect confirmation and send-test actions, durable delivery scheduling,
  retry/backoff, destination health transitions and sanitized persisted failures.
- [x] Tenant-scoped Destinations and Deliveries dashboard screens plus real overview metrics.
- [x] Reversible `0004_telegram_destination` migration verified through upgrade, downgrade to
  `0003_polling` and re-upgrade against PostgreSQL 17.
- [x] Milestone 4 quality/security gates pass: Ruff, strict Pyright, 44 tests, pip-audit and npm
  audit; the production image builds successfully.
- [x] Finite `flask --app wsgi:app poll-reviews` command processes every due app synchronously,
  isolates per-app failures, dispatches durable deliveries and exits with a non-zero status for
  unexpected job failures.
- [x] PostgreSQL advisory locking prevents overlapping cron/manual polling runs, while existing
  app leases and unique review/event/delivery constraints preserve per-item idempotency.
- [x] Durable `polling_executions` history records start/finish timestamps, apps processed,
  new/edited reviews discovered, failures and sanitized job-level failure state.
- [x] Celery Beat and its polling task were removed; transient Telegram deliveries now use
  Celery-native delayed retries while retaining their durable delivery lease.
- [x] Railway deployment documentation defines separate web/worker/poller services and the
  initial `0 17 * * *` UTC schedule; plain Railway PostgreSQL URLs are normalized to Psycopg 3.
- [x] Idempotent `flask --app wsgi:app telegram configure` deployment command registers the
  Telegram webhook, authenticated secret, allowed updates and `/connect` command menu without
  printing credentials; missing or invalid connect codes now receive actionable bot guidance.
- [x] Telegram bot-configuration changes pass all 54 tests, Ruff formatting/lint and strict
  Pyright on the documented Python 3.13 runtime.
- [x] The shared production image binds Gunicorn and its live healthcheck to Railway's runtime
  `PORT`, with port 8000 as the local fallback; Railway runtime environment values override the
  image default, and staging receives the same security controls as production.
- [x] Cron migration quality gates pass: Ruff, strict Pyright, 49 tests, production Python 3.13
  image build, Compose validation and reversible `0005_cron_polling` migration on PostgreSQL 17.
- [x] Destination names on the Destinations and Deliveries screens include accessible,
  provider-specific icons, with variants ready for Telegram, Slack, Discord, email and webhooks.
- [x] Telegram test deliveries use the production review-message formatter with realistic,
  clearly labeled sample review content instead of a generic connection sentence.

### In progress

- [ ] None. Milestone 4 is complete in code.

### Not started

- [ ] Review-card renderer.
- [ ] Daily digest.
- [ ] Billing.
- [ ] Production deployment/hardening.

## Next actions

1. Create the Railway web, worker and poller services described in `docs/RAILWAY.md`, apply
   migration `0005_cron_polling`, and set the poller cron schedule to `0 17 * * *` UTC.
2. Run `flask --app wsgi:app telegram configure` in each deployed Web environment and complete
   the live private-chat/group connection acceptance test.
3. Complete the live acceptance path against a real Google Play app and Telegram chat when both
   provider credentials are available.
4. Begin Milestone 5 with Slack OAuth, then verified email and the signed generic webhook with
   SSRF controls.
5. Add user-editable rating/edit delivery rules when the delivery-settings UI is scheduled.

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

## Blockers

None for the Milestone 4 code path.

Local verification limitations:

- The host Python is 3.14 while the project targets Python 3.13, so all authoritative Python
  checks ran in a disposable Python 3.13 Linux container.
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
- Recovery inspection found the previous session's final combined verification command had no
  recoverable completion result. Its earlier durable checkpoint reported Ruff and Pyright clean
  with 27 tests passing, but additional tests were added afterward; the full 30-test suite and all other
  gates were rerun successfully during recovery.
- The first recovered production-image build exposed a missing explicit `requests` dependency
  required by Authlib's Flask integration. The runtime and lock files now pin `requests`,
  `charset-normalizer`, `urllib3` and Authlib's `joserfc` dependency; no architecture decision
  changed.

## Session log

### 2026-09-11

- Removed the temporary authenticated browser-preview route after visual verification; review-card
  validation now uses staging Telegram deliveries. The worker continues to embed the trusted static
  stylesheet when rendering screenshots.

- Reworked Telegram test deliveries to look like real review notifications while retaining a
  clear test-data footer, and shared the formatter with production review deliveries. Added the
  Playwright/Jinja review-card renderer and multipart Telegram photo upload with text fallback.
  Verified Ruff, strict Pyright, all 62 tests, the production image build and a real 1200×630
  Chromium PNG render.

- Added a shared destination identity treatment so provider icons disambiguate destinations with
  identical names in connection cards and delivery history. Normalized the supplied Telegram,
  Slack, Discord, email and webhook artwork to consistent 24px SVG assets and optical sizing.
  Verified the CSS build, Ruff, strict Pyright and all 60 tests.

- Replaced Celery Beat with a finite Railway cron poller, PostgreSQL overlap protection, durable
  execution history and migration `0005_cron_polling`.
- Preserved asynchronous delivery retries through Celery-native delayed retries and removed the
  now-unused Celery polling task and Compose Beat service.
- Added Railway service/schedule documentation and Railway PostgreSQL URL normalization.
- Verified Ruff, strict Pyright, 49 tests, Compose validation, the Python 3.13 production image,
  reversible PostgreSQL 17 migration lifecycle and an empty finite poller execution.

- Selected Telegram as the first destination and implemented connect, send-test, real-review
  delivery and tenant-scoped delivery history.
- Added encrypted destination configuration, single-use connect codes, authenticated/replay-safe
  webhook ingestion, default app rules and disconnect data cleanup.
- Added durable delivery creation, claims, retries, provider health/error state and a plain-text
  Telegram adapter behind the destination boundary.
- Added migration `0004_telegram_destination`, dashboard UI/metrics and focused provider,
  security, idempotency and end-to-end polling tests.
- Verified 44 tests, Ruff, strict Pyright, pip-audit, npm audit, production image build and the
  PostgreSQL migration lifecycle.

### 2026-09-07

- Reworked the original monolithic `AGENTS.md`.
- Split product, architecture, stack, engineering, security, integrations, UX, infrastructure, billing/admin and roadmap into focused docs.
- Added a mandatory progress/resume protocol.
- Added explicit injection, secrets, OAuth, SSRF, webhook, tenant-isolation and supply-chain security requirements.

### 2026-09-10

- Implemented Milestone 0 without starting authentication or integration features.
- Verified Ruff formatting/lint, strict Pyright, 7 pytest tests, pip-audit and Gitleaks.
- Built and started all six Compose services; readiness reported PostgreSQL and Redis healthy.
- Verified Alembic against PostgreSQL and executed a Celery diagnostic task through Redis.
- Recorded the Milestone 0/Milestone 1 migration-boundary decision and local verification limits.
- Added public-repository ignore rules and a local-development/publishing safety guide.
- Implemented Milestone 1 users, workspaces, authentication, email verification, dashboard shell
  and internal admin skeleton without starting Google Play or delivery integrations.
- Verified Ruff, strict Pyright, 17 pytest tests, pip-audit, npm audit and full-history Gitleaks.
- Verified the first migration against PostgreSQL through upgrade, downgrade and re-upgrade.
- Built the production image and started web, worker, beat, PostgreSQL, Redis and Caddy in an
  isolated Compose project; both health endpoints and the signup page returned successfully.
- Reconstructed the interrupted Milestone 2 session from Git status/diff, recent commits, TODO
  search, implementation files and tests before resuming. Feature implementation is present;
  final verification is the first unfinished task.
- Reran the recovered quality gate: Ruff formatting/lint and strict Pyright passed, and all 29
  pytest tests passed on Python 3.13.
- Reran supply-chain checks: npm audit and pip-audit found no known vulnerabilities, and
  full-history Gitleaks found no leaks.
- Fixed the production-only Authlib import failure found during the first PostgreSQL migration
  attempt, then reran Ruff, strict Pyright, 29 tests and pip-audit successfully.
- Built the corrected production image and verified migration `0002_google_play` on PostgreSQL
  through upgrade, downgrade and re-upgrade to head.
- Started all six services from the corrected image in an isolated Compose project. PostgreSQL,
  Redis and Gunicorn became healthy; Celery worker and Beat started; Caddy returned successful
  live/readiness responses and served the signup page.
- Completed Milestone 2 without beginning polling, destinations, billing or product-UI work from
  later milestones.
- Diagnosed a real manual OAuth 502 as blocked DNS/HTTPS egress from the internal-only Docker
  network. Added least-privilege egress networks for web/worker, sanitized transient OAuth
  failures, corrected the local `PUBLIC_BASE_URL` example, passed Ruff/Pyright and 30 tests, and
  verified a live HTTPS response from Google's discovery endpoint inside the rebuilt web
  container.
- Implemented Milestone 3 durable scheduling, polling, review/event persistence, deduplication,
  edit detection, retries and health states without beginning a destination integration.
- Verified 34 tests plus Ruff, strict Pyright, pip-audit, npm audit and Gitleaks; exercised migration
  `0003_polling` in both directions on PostgreSQL 17 and ran the scheduler task through Redis on
  the full Compose stack.
- Fixed the Gitleaks PR scan's GitHub API 403 with job-scoped `pull-requests: read`; upgraded the
  secret-scan job to `gitleaks-action@v3` and `checkout@v6` for the supported Node 24 runtime.
- Classified the subsequent `generic-api-key` finding in `app/reviews/polling.py` as a false
  positive and added a narrowly anchored line allowlist without weakening other secret checks;
  pinned Gitleaks 8.24.3 then scanned the exact two-commit PR range with no leaks found.
- Disabled Gitleaks' optional PR-comment attempt to preserve least-privilege read-only workflow
  permissions; leak details remain available through the job summary and SARIF artifact.
- Configured pip, Docker, npm and GitHub Actions Dependabot version updates to open against
  `develop`; GitHub-managed security updates continue to target the repository default branch.
- Added a version-scoped Dependabot ignore for `redis-py>=6.5` after its 8.1 PR conflicted with
  Celery 5.6's Redis transport constraint and the pinned runtime lock.
- Reverted both application Docker stages from Python 3.14 to 3.13, constrained
  `requires-python` to `<3.14`, and suppressed Python 3.14+ Docker updates until the Celery stack
  officially supports that runtime.
- Replaced misleading `Healthy` labels with `Connected` on the Apps screen and fixed the overview
  to list verified apps when its connected-app metric is nonzero; added browser-flow regression
  coverage and passed Ruff, strict Pyright and all 34 tests on Python 3.13.
