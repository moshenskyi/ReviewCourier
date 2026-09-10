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
beat
postgres
redis
```

Same application image may serve `web`, `worker`, and `beat` with different commands.

Do not create a separate renderer microservice initially; keep Playwright in the worker image and limit renderer concurrency.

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
beat x1
postgres
redis
```

### Around 1000 apps

Still modest for daily/hourly polling.

Likely:

```text
web x1–2
poll worker x1–2
delivery/render worker x1–2
beat x1
```

Separate Celery queues when useful:

```text
poll
delivery
render
maintenance
```

Do not run high Chromium concurrency; it is likely the first RAM-heavy component.

## Poll spreading

Never enqueue every daily app at one timestamp.

Use persisted `next_poll_at` + jitter and a scheduler scan.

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
