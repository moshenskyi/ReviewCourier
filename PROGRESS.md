# PROGRESS.md — Session checkpoint

> This is the canonical resume point for a new AI-agent session.
> Update it at the end of every substantial implementation session.

Last updated: **2026-09-10**

## Current status

**Phase:** Implementation  
**Current milestone:** Milestone 1 — Auth + dashboard shell complete

**Code status:** Account/workspace foundation and browser flows implemented and verified.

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
- [x] Celery worker and Celery Beat process roles.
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

### In progress

- [ ] None. Milestone 2 has not started.

### Not started

- [ ] Google OAuth + Google Play review adapter.
- [ ] Poll scheduler/deduplication.
- [ ] First messenger destination.
- [ ] Review-card renderer.
- [ ] Daily digest.
- [ ] Billing.
- [ ] Production deployment/hardening.

## Next actions

1. Begin Milestone 2 with the Google OAuth and Google Play credential-boundary design.
2. Verify current Google Play Developer API authorization and review API behavior against official documentation.
3. Add encrypted-at-rest integration credentials and tenant-scoped app-connection models.
4. Implement the Google Play adapter behind the documented integration interface.
5. Add connection verification, error-state and tenant-isolation tests before polling work.

## Known assumptions / unresolved decisions

- `ReviewCourier` is a **working name**, not legally cleared and domain availability has not been reserved.
- Public Google OAuth may require Google verification before broad launch.
- Billing default is Lemon Squeezy, but legal/payout availability for the final business jurisdiction must be verified before production.
- First destination implementation should probably be Discord or Telegram because the integration path is small; decide during Milestone 4.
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

## Blockers

None for Milestone 1.

Local verification limitations:

- The host only has Python 3.9, so all Python 3.13 checks ran in a disposable Linux container.
- The GitHub Actions workflow was validated structurally but cannot be executed locally as a
  hosted GitHub run.
- Local Caddy startup was verified over HTTP. Real-domain certificate issuance/TLS was not
  applicable without a production hostname.
- Production email delivery was not sent because no live Resend credentials/domain were placed
  in the local environment; its adapter and Celery registration are covered structurally, while
  a real provider smoke test remains a deployment task.

## Session log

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
