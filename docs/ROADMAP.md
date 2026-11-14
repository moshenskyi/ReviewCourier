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

### Auth follow-up — Forgot password

Implemented with migration `0009_password_reset`. Staging email-link acceptance remains
required before public launch.

- Add a “Forgot password?” link on login, an email request form and a new-password form.
  Show the same confirmation for registered and unknown addresses.
- Reuse the auth module and existing Resend/Celery email infrastructure. Queue email outside
  the web request with bounded retries and idempotent delivery. Build reset links from the
  configured public base URL.
- Persist short-lived, cryptographically random, single-use reset challenges in PostgreSQL,
  storing only a token digest. A new request invalidates earlier challenges. Consume the
  challenge and update the password atomically so concurrent submissions cannot reuse it.
- Apply CSRF protection, per-IP and per-account rate limits, the existing password policy and
  Argon2id hashing. Keep reset tokens out of logs, broker arguments and referrer headers.
- After success, invalidate existing login sessions and remaining reset challenges, then return
  the user to login. Preserve the account's email-verification status.
- Include the migration and tests for request/reset success, generic unknown-email responses,
  invalid/expired/reused/superseded tokens, concurrent submission, password validation, CSRF,
  rate limits, email retries and session invalidation. Verify the old password fails and the
  new password succeeds through normal login, then exercise the email-link flow in staging.

### Planned auth follow-up — Show password

- Add “Show password” / “Hide password” controls to the login password field and both
  registration password fields, reusing the existing auth field template.
- Keep each field masked by default and toggle its visibility only on explicit user action,
  preserving its value, focus and autocomplete behavior.
- Use accessible non-submit buttons with clear labels, keyboard support, visible focus and
  screen-reader state. Keep the forms usable with JavaScript disabled.
- Add browser coverage for default masking, independent show/hide toggles, keyboard interaction,
  retained values and normal form submission. Verify mobile layout and password-manager autofill.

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
- DDoS protection and abuse rate limiting.
- security review;
- legal pages;
- monitoring;
- load test.

### DDoS protection

Complete before public launch.

- Select and configure managed upstream protection for volumetric attacks and HTTP floods,
  including web application firewall rules. Document provider coverage, limits and cost.
- Route public traffic through the protected edge and restrict direct origin access, including
  hosting-provider URLs. Validate the trusted proxy chain and client-IP headers to prevent
  spoofing or bypassing rate limits.
- Extend the existing Redis-backed limiter with shared global, per-IP and appropriate
  per-account/workspace limits for the routes in `docs/SECURITY.md` section 10, including signup.
  Define safe behavior during limiter outages and return `429` with retry guidance when limited.
- Enforce request-size, connection-timeout and concurrency limits at ingress, plus bounded
  web/worker resources and database/queue capacity. Keep OAuth callbacks and authenticated
  provider webhooks working with narrowly scoped edge rules and durable webhook acceptance.
- Monitor blocked requests, error rates, latency, resource saturation and queue depth. Add
  actionable alerts and an incident runbook for mitigation, recovery and cost control.
- Verify with controlled, bounded load tests in an isolated staging environment. Cover shared
  limits across web processes, forged forwarding headers, direct-origin bypass, oversized/slow
  requests, limiter outages and recovery. Record tested capacity and remaining protection limits,
  and verify legitimate login, OAuth and webhook flows remain usable at the tested load.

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
