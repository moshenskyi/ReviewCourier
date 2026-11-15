# Infrastructure and operations

## MVP deployment

Single Linux VPS is enough.

Recommended starting size because Chromium can spike memory:

```text
2 vCPU
4 GB RAM
40+ GB SSD
```

## Docker Compose services

```text
caddy
web
worker
postgres
redis
```

The same application image serves `web`, `worker`, and a finite `poller` cron job with different
commands. There is no always-running scheduler process. See `docs/RAILWAY.md` for the production
service commands and schedule.

Do not create a separate renderer microservice initially. Playwright stays in the worker image, and
a short-lived Redis lock permits one Chromium render at a time across worker processes and replicas.
`REVIEW_CARD_RENDER_LOCK_SECONDS` bounds stale-lock recovery; workers wait at most
`REVIEW_CARD_RENDER_WAIT_SECONDS` before using the text-only fallback. The defaults are 60 and
3 seconds. The lock lease must be 60–300 seconds, exceeding the Telegram task's 40-second soft and
45-second hard deadlines. Wait time accepts 0–30 seconds. Images have fixed 1200px width and at most
2400px height, with a 10 MiB compressed PNG bound and dimension-bounded decompression validation.
Chromium has JavaScript and service workers disabled, and all page resource requests are blocked.
Rendering or explicit image-format/size rejection selects a durable text fallback before sending.

## Network

Public:

```text
80
443
```

Private only:

```text
PostgreSQL
Redis
Celery
```

Use firewall + Docker network boundaries. PostgreSQL and Redis stay on an internal backend
network. Web and worker processes also join a separate outbound-capable network because OAuth,
email and provider adapters require internet access; no application container publishes a host
port directly.

## Generated images

MVP:

```text
render temp image
→ send
→ delete
```

Do not persist every review image.

Add S3-compatible object storage only if later features need retained media.

## Scaling

### 0–100 customers

```text
web x1
worker x1
poller cron x1 per scheduled execution
postgres
redis
```

### Around 1000 apps

Still modest for daily/hourly polling.

Likely:

```text
web x1–2
delivery/render worker x1–2
poller cron x1 per scheduled execution
```

Separate Celery queues when useful:

```text
delivery
render
maintenance
```

Do not run high Chromium concurrency; it is likely the first RAM-heavy component.

## Poll cadence and overlap

Production initially invokes the poller daily at `0 17 * * *` UTC. The hosting schedule can be
changed independently to every few hours or hourly; `apps.next_poll_at` and
`poll_frequency_minutes` continue to decide which apps are actually due.

The finite poller processes due apps in bounded database-claimed batches and exits. A PostgreSQL
advisory lock prevents overlapping manual or scheduled executions. Per-app leases and unique
review/event/delivery constraints preserve idempotency.

## Observability

Minimum:

- structured logs;
- Sentry-compatible exceptions;
- request/task correlation IDs;
- uptime monitor;
- health endpoints.

```text
GET /health/live
GET /health/ready
```

Readiness checks:

- PostgreSQL;
- Redis.

Do not call Google/Slack/etc. from readiness.

Useful metrics:

```text
poll_success_total
poll_failed_total
reviews_fetched_total
new_reviews_total
delivery_success_total
delivery_failed_total
queue_latency
poll_duration
render_duration
```

## Backups

PostgreSQL:

- daily automated backup;
- at least 7-day retention initially;
- backup copied off the primary VPS;
- encrypted;
- restore tested periodically.

A backup that has never been restored is not a proven backup.

## CI/CD

PR:

```text
ruff
pyright
pytest
pip-audit
secret scan
```

Main:

```text
build image
deploy
run migrations
health check
```

Do not complete deployment if migrations fail.

## Production process

- run container processes as non-root;
- use immutable images;
- secrets injected at runtime;
- migrations as a distinct deployment step;
- graceful worker shutdown;
- Celery tasks with acknowledgement/retry settings chosen to preserve idempotency.

## Capacity signals before scaling

Scale based on:

```text
queue latency
CPU
RAM
PostgreSQL query latency
connection pool pressure
render latency
provider latency
delivery error rate
```

Not based only on customer count.

## Disaster / provider failure states

The UI should distinguish:

```text
Healthy
Transient outage / Retrying
Needs attention
Disabled
```

Provider outage must not corrupt application state or cause uncontrolled duplicate notifications.
