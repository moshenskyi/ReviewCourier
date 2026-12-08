# WORK_HISTORY.md — ReviewCourier

> Archived completed work and session history. Keep PROGRESS.md limited to the current milestone.
> Move the prior milestone's completed items here before starting a new milestone.

## Completed during Milestone 5 and auth follow-up before the Milestone 6 revision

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


## Completed during Milestone 6

- [x] Tenant-scoped Telegram review-card opt-in is persisted disabled-by-default and exposed on the
  Destinations screen; Slack remains text-only because incoming webhooks cannot upload files.
- [x] Test and real review events build length-bounded card DTOs from stored event snapshots, with
  fixed Jinja/CSS templates, autoescaping, JavaScript disabled and polished long-text clipping.
- [x] Celery workers render transient 1200×630 PNGs through bundled headless Chromium and upload
  them with the bounded review text retained as the Telegram caption.
- [x] A short-lived Redis lock permits one Chromium render across worker processes/replicas; busy,
  Redis, template, browser and invalid-image failures fall back to normal text delivery.
- [x] Reversible `0007_review_cards` migration passed upgrade, downgrade to
  `0006_slack_destination` and re-upgrade against PostgreSQL 17.
- [x] Milestone 6 gates pass: Ruff, strict Pyright, 72 tests, pip-audit, npm audit, full-history
  Gitleaks, production image build and real Chromium renders for normal and maximum-length cards.

## Completed during Milestone 5 before the Milestone 6 switch

- [x] Least-privilege Slack OAuth requests only `incoming-webhook`, uses a ten-minute Redis-backed
  state, derives the exact callback from `PUBLIC_BASE_URL` and lets Slack select the target channel.
- [x] Slack OAuth grants are schema/scope validated; channel-bound webhook URLs are encrypted with
  destination/workspace/type-bound AES-GCM associated data and never returned to the browser.
- [x] Slack test and real-review messages use the durable delivery lease/retry pipeline; revoked
  hooks move to needs-attention, transient/429 failures retry, and untrusted Slack control
  characters are escaped to prevent review-supplied mentions or links.
- [x] Tenant-scoped Slack reconnect, send-test and disconnect UI/routes are integrated with default
  per-app rules, delivery history and secret deletion/cancellation on disconnect.
- [x] Reversible `0006_slack_destination` migration passed upgrade, downgrade to
  `0005_cron_polling` and re-upgrade against PostgreSQL 17.
- [x] Slack slice quality/security gates pass: Ruff, strict Pyright, 67 tests, pip-audit, npm audit,
  full-history Gitleaks and a Python 3.13 production image build.
- [x] Fixed the live Slack OAuth callback token exchange for Authlib by reusing the redirect URI
  restored from cached OAuth state. The focused Slack suite, Ruff and strict Pyright pass.

## Completed before Milestone 5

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

## Session log

### 2026-11-14

- Resumed Milestone 5 and implemented verified email destinations plus signed generic webhooks
  through the existing durable delivery pipeline. Archived the Milestone 6 completed list.
- Added tenant-scoped dashboard flows, encrypted configuration, verification-code lifecycle,
  timestamped signatures, public-IP pinning with verified TLS, response/timeout bounds and
  duplicate/retry recovery protection. Documented receiver and deployment/rollback contracts.
- Verified Ruff, strict Pyright, all 136 tests, PostgreSQL 17 migration upgrade/downgrade/re-upgrade,
  competing delivery sessions, desktop/mobile Chromium rendering, full Python/npm dependency
  audits, history/current-source secret scans, CSS, Compose and production image startup.
- Updated existing vulnerable dependency pins to their published fixes. The production build
  recovered a Docker Hub frontend timeout using the built-in builder. Live staging acceptance
  remains pending.

### 2026-09-27

- Completed Milestone 6 review-card rendering: tenant-scoped Telegram opt-in, real/test event card
  construction, bounded and autoescaped Jinja/CSS output, searchable captions and safe text fallback.
- Added a distributed Redis render lock, fixed browser timeouts, transient PNG handling, long-text
  visual bounds and reversible migration `0007_review_cards`.
- Verified Ruff, strict Pyright, 72 tests, pip-audit, npm audit, full-history Gitleaks, PostgreSQL 17
  migration reversibility, the production image build and normal/maximum-length Chromium renders.

### 2026-09-12

- Began Milestone 5 with the complete Slack slice: least-privilege OAuth, encrypted channel-bound
  webhook configuration, reconnect/test/disconnect UI, durable review delivery, safe text
  formatting, provider error mapping and migration `0006_slack_destination`.
- Verified Ruff, strict Pyright, 67 tests, npm audit, pip-audit and full-history Gitleaks. Built the
  Python 3.13 production image and exercised the migration upgrade/downgrade/re-upgrade lifecycle
  against an isolated PostgreSQL 17 instance; removed that temporary database afterward.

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

## Milestone 6 acceptance checkpoint — 2026-11-15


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

## Milestone 7 staging template validation — 2026-11-15

- User authorized live sends to Slack channel `C0C4NTP7ZK8` in Review Courier Test and
  `moshenskyi.nazariy@gmail.com`. The user has no webhook receiver yet.
- Deployed tested local source to Railway staging. Latest styled-card deployment is
  `a20416f5-0dba-4fa6-b3c4-aab7377a824b`. Verified all seven changed runtime files against local
  SHA-256 fingerprints, migration `0010_card_delivery_outcomes` and public readiness `200`.
- Sent test/new/edited notifications through Celery to each authorized destination. The initial
  six rows completed with one attempt each at 18:59 UTC. Inspected matching dashboard history,
  Slack receipt and Gmail HTML receipt. Gmail placed test/edited emails in Inbox and the new-review
  formatting-safety sample in Spam with its generic similar-to-spam explanation. Staging uses
  `onboarding@resend.dev`. No mail-folder or sender settings were changed.
- Actual Slack plain-text sections collapsed line breaks. Switched to literal rich-text elements,
  added regression proof and rechecked three Slack messages at 19:10 UTC. The user then requested
  a more user-friendly layout. Added native cards with a rating-colored left border, bold app and
  review title, gold stars plus numeric rating and smaller context metadata. Block attachments
  provide the accent while native text elements keep review strings inert.
- Verified final test/new/edited card rendering in Slack at 19:22 UTC. All three rows are Delivered
  with one attempt each. The final source passes all 203 tests, Ruff format/lint and strict Pyright.
- Staging has Web, Postgres and Redis services with no persistent worker/poller. Used dedicated
  queues and bounded 180-second Celery workers, stopping each after its batch. Three clearly
  labelled synthetic review records remain in `com.dnl.underthedeck` in Dev Notes Lab. Real Google
  Play polling, phone acceptance, live connection/disconnection and webhook acceptance remain open.
- An initial Slack recheck tried to create another delivery for an already delivered event. The
  database uniqueness constraint rejected it and the transaction rolled back before any send.
  Rechecks then used fresh synthetic review events, preserving existing history.

| Final presentation check | Delivery UUID |
|---|---|
| Slack test card | `a5d91541-f2bd-563b-9a41-6a659f0133f0` |
| Slack new-review card | `5185fb1e-04a2-5c02-8215-d5eaccaced3f` |
| Slack edited-review card | `67931d5b-5fab-567a-90ed-e9e5b80a1159` |
| Email test | `906b1fd2-355a-5d85-aa5e-cd62c1b08b4e` |
| Email new review | `0c5a9409-0e8c-5797-8f34-02b21eff4814` |
| Email edited review | `10b87e96-5914-544b-96a2-159e4ec0b2eb` |

- [Test notification](https://reviewcouriertest.slack.com/archives/C0C4NTP7ZK8/p1794770541502169)
- [New review](https://reviewcouriertest.slack.com/archives/C0C4NTP7ZK8/p1794770541701989)
- [Edited review](https://reviewcouriertest.slack.com/archives/C0C4NTP7ZK8/p1794770541894579)
