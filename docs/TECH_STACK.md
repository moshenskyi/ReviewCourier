# Technology stack

These are default choices. Do not replace them casually.

## Runtime

- **Python 3.13**
- **Flask 3.x**
- **Gunicorn** for production WSGI
- **Jinja2** server-rendered HTML
- **HTMX + Alpine.js** for small interactive flows
- **Tailwind CSS** for the product UI

No React SPA for MVP.

## Persistence

- **PostgreSQL 17+**
- **SQLAlchemy 2.x**
- **Alembic**
- PostgreSQL is the source of truth.

## Jobs

- **Celery 5.x**
- **Redis 7.x**
- Hosting-provider cron invoking the finite `flask --app wsgi:app poll-reviews` command

Redis is not durable business storage.

## HTTP / integrations

- **httpx**
- **Authlib** for OAuth 2.0
- Provider-specific adapters in `app/providers/` and `app/destinations/`

Always set connect/read/write timeouts on outbound HTTP.

## Auth / browser security

- **Flask-Login**
- **Flask-WTF** / CSRF protection for browser forms
- **argon2-cffi** for password hashing
- Secure, HttpOnly cookies

## Validation

- Use explicit DTO/schema validation for external payloads.
- **Pydantic v2** is the default choice for provider/webhook boundary models.
- Never pass arbitrary external JSON directly into domain/services.

## Rendering

- **Playwright for Python**
- Headless Chromium
- HTML/CSS/Jinja2 templates → screenshot → PNG/WebP

Rendering runs in Celery workers, never synchronously inside the Flask request path.

## Billing

Default adapter target:

- **Lemon Squeezy** as Merchant-of-Record-style provider candidate.

Alternative:

- Stripe Billing.

Domain code depends on `BillingProvider`, not vendor SDK types.

## Email

Use a transactional provider via abstraction. Do not run a public SMTP server.

Resend handles account verification, destination verification and review notifications through
HTTP adapters. Destination delivery uses the existing durable queue and provider idempotency
keys. It reuses `RESEND_API_KEY` and `MAIL_FROM`.

## Quality

- **Ruff** — formatting/lint
- **Pyright** — type checking
- **pytest**
- **pip-audit**
- **gitleaks** or equivalent secret scanner
- Dependabot/Renovate for dependency updates

## Observability

- standard structured logging or `structlog`;
- Sentry-compatible error reporting;
- health endpoints;
- metrics added when operationally useful.

## Deployment

- Docker
- Docker Compose
- Caddy as default TLS reverse proxy
- Railway as the initial production target; Linux VPS remains a supported alternative

Do not introduce Kubernetes before measured need.
