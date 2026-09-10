# PROGRESS.md — Session checkpoint

> This is the canonical resume point for a new AI-agent session.
> Update it at the end of every substantial implementation session.

Last updated: **2026-09-10**

## Current status

**Phase:** Implementation  
**Current milestone:** Milestone 0 — Bootstrap complete  
**Code status:** Production-oriented foundation implemented and verified.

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
- [x] Alembic connectivity verified against PostgreSQL; no product schema was created.
- [x] Celery task dispatch and worker execution verified through Redis.
- [x] Full Compose startup and health routing through Caddy verified.
- [x] Local-development and public-repository safety instructions documented.

### In progress

- [ ] None. Milestone 1 has not started.

### Not started

- [ ] Auth + workspace model.
- [ ] Google OAuth + Google Play review adapter.
- [ ] Poll scheduler/deduplication.
- [ ] First messenger destination.
- [ ] Review-card renderer.
- [ ] Daily digest.
- [ ] Billing.
- [ ] Production deployment/hardening.

## Next actions

1. Begin Milestone 1 by defining `users`, `workspaces` and `workspace_members` models.
2. Create the first reversible Alembic migration for those Milestone 1 tables.
3. Implement signup/login/email-verification services and browser security controls.
4. Add the dashboard navigation and internal-admin skeleton without integration features.
5. Add tenant-isolation and authentication tests before starting Google Play work.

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
  must set `REVIEWCOURIER_ENV=production` and inject unique `DATABASE_URL`, `REDIS_URL` and
  `SECRET_KEY` values at runtime.
- The test profile uses in-memory SQLite for fast factory/unit tests. PostgreSQL behavior and
  Alembic connectivity are additionally exercised through the real Compose service.

## Blockers

None for Milestone 0.

Local verification limitations:

- The host only has Python 3.9, so all Python 3.13 checks ran in the built Linux container.
- This supplied workspace has no Git repository metadata, so Git status/diff and history-based
  local secret scanning could not run. Gitleaks passed in `--no-git` filesystem mode; CI is
  configured to scan full history when the files are placed in a GitHub repository.
- The GitHub Actions workflow was validated structurally but cannot be executed locally as a
  hosted GitHub run.
- Local Caddy startup was verified over HTTP. Real-domain certificate issuance/TLS was not
  applicable without a production hostname.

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
