# AGENTS.md — ReviewCourier

> **ReviewCourier** is a working product name. It replaces the previous working name `ReviewRelay`.
> The name has only received a basic web-collision check; this is **not** trademark clearance.

This file is intentionally short. It is the entry point for AI coding agents, not the full specification.

## Mission

Build a small SaaS for mobile developers that:

1. connects to Google Play;
2. polls new/edited app reviews;
3. normalizes and deduplicates them;
4. applies user filters and digest rules;
5. delivers them to Slack, Discord, Telegram, Email or a signed Generic Webhook;
6. optionally renders a polished review card;
7. shows connection health and delivery history in a web dashboard.

Core value:

> **Your app reviews, where your team already works.**

The product must remain useful without LLM/AI features.

## Required reading order for every new session

1. `AGENTS.md`
2. `PROGRESS.md`
3. Only the relevant document(s) from `docs/` for the task.

Do **not** load every design file unless the task actually needs them.
Read `WORK_HISTORY.md` only when historical implementation context is needed.

## Documentation map

| Need | Read |
|---|---|
| Product scope, plans, non-goals | `docs/PRODUCT.md` |
| Runtime architecture, modules, data flow | `docs/ARCHITECTURE.md` |
| Fixed technology choices | `docs/TECH_STACK.md` |
| Clean code, layering, dependency rules | `docs/ENGINEERING.md` |
| Auth, secrets, injections, SSRF, data protection | `docs/SECURITY.md` |
| Google Play + messenger integration flows | `docs/INTEGRATIONS.md` |
| Website, onboarding, dashboard, visual rules | `docs/UX.md` |
| Docker, deployment, scaling, backups, observability | `docs/INFRASTRUCTURE.md` |
| Payments, plans and internal admin | `docs/BILLING_ADMIN.md` |
| Milestones and future scope | `docs/ROADMAP.md` |
| Completed milestones and dated session history | `WORK_HISTORY.md` |

## Architecture rules that cannot be silently changed

- Start as a **modular monolith**.
- Backend is **Python + Flask**.
- PostgreSQL is the source of truth.
- Redis is broker/cache, not the source of business state.
- Background work uses Celery; external polling/rendering/delivery must not run in a web request.
- Core/domain code does not depend on Slack/Telegram/Google payload shapes.
- Integrations are adapters behind explicit interfaces.
- All background tasks that can be retried must be idempotent.
- Credentials are encrypted at rest and never logged.
- All SQL is parameterized through SQLAlchemy; no string-built SQL with user input.
- User-provided review text is untrusted input.
- Generic webhooks require SSRF protection before public launch.
- Do not introduce microservices, Kubernetes, Kafka, React SPA, or an LLM dependency without a measured need and an explicit architecture decision.

## Agent workflow

Before changing code:

1. Read `PROGRESS.md`.
2. Read only relevant docs from the table above.
3. Inspect existing code/tests before proposing new structure.
4. If a third-party API is involved, verify current official documentation rather than guessing.
5. Keep the change scoped; do not bundle unrelated refactors.

Before starting a new milestone:

1. move every item under `PROGRESS.md` → `Completed` into `WORK_HISTORY.md`;
2. start a fresh `Completed` list containing only work from the new current milestone;
3. move dated session-log entries into `WORK_HISTORY.md` rather than accumulating them in
   `PROGRESS.md`.

Before ending a substantial coding session:

1. run the relevant tests/lint/type checks;
2. update `PROGRESS.md`;
3. record new architecture/security decisions there or in the appropriate doc;
4. state blockers/assumptions explicitly;
5. leave a concrete `Next actions` list.

## Definition of Done

A feature is not done until it has, where applicable:

- validation;
- authorization / tenant check;
- error state visible to the user;
- migration;
- logs without sensitive data;
- tests;
- idempotency/retry behavior for background jobs;
- secure handling of external payloads/secrets;
- documentation updates if behavior or architecture changed.

## Product acceptance path

The first useful end-to-end path is:

```text
Sign up
→ Connect Google Play
→ Add package
→ Verify access
→ Connect one destination
→ Send test notification
→ Poll a real review
→ Deliver it
→ Show delivery in dashboard
```

Build this path reliably before expanding breadth.
