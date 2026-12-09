# Roadmap

The first release includes Slack and email notification templates and a documented webhook payload,
alongside validation and release readiness for the individual-review delivery path. Daily digest is
scheduled after the first release.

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
- card attachments for Telegram individual-review and test notifications;
- renderer concurrency limit;
- best-effort rendering with prompt text-only fallback when rendering is unavailable;
- delivery history that distinguishes card delivery from text fallback.

### Agreed delivery behavior

Implemented with migration `0010_card_delivery_outcomes`. Automated tests and production-runtime
checks cover the behavior below. Accepted on staging on 2026-11-15 after live Telegram test,
new-review, edited-review and forced-text-fallback checks, user-confirmed phone readability and
matching Delivered history records. The live review batch used synthetic fixtures; live Google
Play polling remains a separate release check.

- Telegram automatically attempts a card for each individual-review and test notification.
  Card delivery is the standard presentation and has no customer-controlled enable/disable toggle.
  This applies to existing destinations, including those with the old card setting disabled.
- Send one image per review with an empty caption. Include the complete review and its details
  inside the image.
- Keep one consistent card design and width, with height adapting to fit the full review at a
  readable font size. Include app name, rating, author, date, title and available version/language
  metadata. Verify multilingual readability.
- Bound image dimensions and rendering resources. Content that exceeds the rendering limits
  uses one text-fallback message.
- Edited-review cards explicitly display “Edited review” and the latest review-change date.
- When Telegram explicitly rejects the image format or size, switch that delivery to text
  fallback. Rate limits, access failures and network errors follow the existing delivery-error
  and bounded-retry rules.
- Keep fallback delivery to one text message. If the review exceeds that message's capacity,
  send a clearly marked excerpt and retain the complete review in storage.
- Record image delivery or text fallback with a sanitized fallback reason in delivery history.
  A successful text fallback counts as a delivered review.

### Acceptance checks

- Existing and new Telegram destinations automatically deliver caption-free cards through the
  normal test and real-review entry points, including destinations with the old setting disabled.
- Render short and 500-character reviews, title/body combinations, multiline text, long words,
  CJK, right-to-left text and emoji. Verify complete readable text and bounded image dimensions
  using the production Chromium runtime.
- Edited-review cards show the correct label, event-snapshot content and latest review-change
  date. Missing optional metadata is handled gracefully.
- Exercise concurrent rendering, a busy renderer, Redis failure, browser failure, oversized
  content, invalid PNGs and explicit image-upload rejection. Each fallback records its reason
  and produces one bounded text message with visible truncation when required.
- Verify retry and claim recovery, duplicate-task suppression, workspace isolation, disconnect
  behavior and migration/rollback safety. Cover recovery after Telegram acceptance and before
  the success commit, and document the remaining duplicate-delivery risk.
- Verify untrusted review text stays escaped, browser resources remain bounded and generated
  images remain transient worker data.
- Complete live Telegram test, new-review, edited-review and forced-text-fallback acceptance,
  checking actual phone readability and matching delivery-history outcomes.

## Milestone 7 — Destination templates

Added to the first-release scope on 2026-11-15. This slice follows accepted Telegram Milestone 6,
followed by final live Slack, email and webhook acceptance.

Implemented and deployed to staging on 2026-11-15. All 203 automated tests, Ruff and strict
Pyright pass. Production Chromium email previews pass at phone/desktop widths. Actual Slack cards
and Gmail test/new/edited receipts were inspected with matching Delivered history rows. The user
requested a more visual Slack presentation after the initial text layout, leading to native cards
with a rating-colored border and clearer content hierarchy. Phone confirmation, live webhook
acceptance and the remaining connection/polling checks are tracked in `PROGRESS.md`. The webhook
receiver is not available yet. No new migration or configuration is required.

### Slack

- Add a consistent structured message using Slack blocks, with readable plain-text fallback.
- Show app name, rating, author, review date, title/body and available version/language metadata.
  Label edited reviews and test notifications clearly, using the stored event snapshot for reviews.
- Bound output to provider limits, visibly mark excerpts and escape untrusted review content so
  it cannot create mentions or injected links. Retain complete review content in storage.

### Email

- Add a responsive HTML review email with an equivalent plain-text alternative through the
  existing Resend adapter. Use the existing product styling and a subject identifying the app
  and new-review, edited-review or test notification.
- Include the same review content and available metadata as Slack, with escaped HTML, readable
  multiline text and clear edited-review dates. Keep the content usable on mobile and desktop.

### Webhook

- Document the existing signed JSON payload as the current-release webhook format, including
  complete examples for `review.created`, `review.updated` and `test.notification`.
- Document optional review fields, event and delivery identifiers, signature verification,
  timestamp checks and receiver deduplication. Verify examples against actual emitted payloads.

### Implementation and acceptance

1. Extend the existing destination message preparation and provider adapters. Reuse normalized
   event snapshots, background delivery, encryption, workspace isolation, leases and bounded
   retries. Keep provider presentation in destination code.
2. Implement Slack templates and focused tests, then HTML/plain-text email templates and tests,
   then webhook examples and contract checks.
3. Exercise dashboard tests and polled new/edited reviews, including missing metadata, long text,
   multiline content, emoji, multilingual text and malicious formatting/HTML. Verify output limits,
   retry behavior, disconnect handling and matching delivery-history outcomes.
4. Complete staging connect/verify/test/review/disconnect acceptance for all three destinations.
   Inspect Slack and email on mobile and desktop. Use a controlled webhook receiver to verify
   signed bodies and stable delivery identifiers across retries.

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

### Google Play MCP

Implemented on 2026-12-08 as a local trusted-operator stdio slice; the current release milestone
remains unchanged. Live Google/client acceptance and exact quota/history guidance verification
remain pending. Setup and execution decision: [Google Play MCP](GOOGLE_PLAY_MCP.md).
Implementation ticket: [MCP-001 — Direct Google Play review tools](tickets/google-play-mcp.md).

- Fetch review content directly from Google Play API without relying on or populating our
  stored review archive. Authentication and credential storage are a separate concern.
- Expose `list_reviews`, `get_review`, `reply_to_review` and `check_app_access`, using an
  explicit package name and authorized Google connection.
- Support optional `ratings` on `list_reviews`: omit for all ratings, `[1]` for one star,
  or `[1, 2, 3]` for multiple ratings. Validate integers 1–5 and filter retrieved pages.
- Bound pagination, report scanned coverage and return continuation information for partial
  results. Do not imply access to every historical review.
- Let the MCP client perform translation, thematic grouping and reply drafting. Require
  explicit approval of the exact target/text before publishing or updating a reply.
- Verify current Google API contracts and permissions, and document MCP transport/authentication
  and execution flow before implementation. Preserve existing security and architecture rules.
- Exclude stored history, delivery tools, automatic replies, server-side AI and broader Play
  Console management. The broader V2 reply workflow remains separate.

### Daily digest

Deferred until after the first release.

- timezone;
- aggregation;
- digest scheduling;
- digest template.

### V1.1

- App Store Connect reviews.
- Microsoft Teams.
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
