# Roadmap

## Milestone 0 — Bootstrap

- Flask app factory.
- Config profiles.
- PostgreSQL.
- SQLAlchemy/Alembic.
- Redis/Celery worker plus a finite hosting-provider cron poller.
- Docker Compose.
- tests/lint/typecheck/security scans.
- CI.

## Milestone 1 — Auth + dashboard shell

- User.
- Workspace.
- Signup/login/verification.
- Basic dashboard nav.
- Internal admin skeleton.

## Milestone 2 — Google Play

- Google OAuth.
- Encrypted credential storage.
- Add/verify package.
- Reviews API adapter.
- Normalized review mapper.

## Milestone 3 — Polling

- due-app cron poller;
- lease/concurrency protection;
- review persistence;
- dedupe;
- edited-review detection;
- retries;
- connection-health states.

## Milestone 4 — First destination

Choose Discord or Telegram.

- connect;
- send test;
- deliver real review;
- delivery history.

This milestone must complete the first end-to-end customer value path.

## Milestone 5 — Slack + Email + Webhook

- Slack OAuth;
- verified email destination;
- signed custom webhook;
- SSRF controls.

## Milestone 6 — Review-card rendering

- Jinja HTML/CSS;
- Playwright;
- optional card attachment;
- renderer concurrency limit;
- graceful text-only fallback.

## Milestone 7 — Daily digest

- timezone;
- aggregation;
- digest scheduling;
- digest template.

## Milestone 8 — Billing

- checkout;
- billing webhook;
- customer portal;
- server-side plan limits;
- reconciliation.

## Milestone 9 — Production hardening

- deletion/retention;
- backups and restore test;
- rate limiting;
- security review;
- legal pages;
- monitoring;
- load test.

## Post-MVP

### V1.1

- App Store Connect reviews.
- Microsoft Teams.
- richer Slack blocks.
- themes/custom branding.
- multiple members.

### V1.2

- sentiment/category extraction;
- review trends;
- anomaly detection;
- release-correlated review spikes.

### V2

- reply workflow;
- approval;
- suggested responses;
- issue creation in GitHub/Jira/Linear;
- public API.

AI must remain opt-in and must never be required for basic review collection/delivery.
