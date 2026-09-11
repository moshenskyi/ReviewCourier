# Railway deployment

ReviewCourier runs from one Docker image as three Railway services plus managed PostgreSQL and
Redis. Do not create a Celery Beat service.

## Services

Create three services from this repository. The Web service can use the image's default command;
override the start command for Worker and Poller in Railway's service settings:

| Service | Start command | Lifetime |
|---|---|---|
| Web | Image default (`gunicorn` binds to `${PORT:-8000}`) | Always running |
| Worker | `celery --app=app.tasks.celery_app:celery_app worker --loglevel=INFO --concurrency=2` | Always running |
| Poller | `flask --app wsgi:app poll-reviews` | Exits after each run |

Set the Poller service's **Cron Schedule** to:

```text
0 17 * * *
```

Railway evaluates the five-field expression in UTC. Change that service setting to adjust the
deployment cadence; application code does not contain the schedule. Railway cron services must
exit when complete, and Railway skips a scheduled invocation when its previous invocation is
still active. ReviewCourier additionally holds a PostgreSQL advisory lock for the entire run, so
manual or cross-service invocations cannot overlap.

## Shared resources and variables

Attach the same PostgreSQL database and Redis service to Web, Worker, and Poller. Provide every
service with the production variables documented in `.env.example`; at minimum, use Railway
reference variables for `DATABASE_URL` and `REDIS_URL`, set `CELERY_BROKER_URL` to the Redis URL,
and set `REVIEWCOURIER_ENV=production` (or `staging` for a staging environment). Both deployed
profiles require the same explicit secrets and enable the same secure browser controls.

Set `PUBLIC_BASE_URL` to the Web service's external Railway HTTPS URL, with no internal port
suffix (for example, `https://reviewcourier.example.com`, not a URL ending in `:8000`). Railway's
runtime variables override Dockerfile defaults, so `REVIEWCOURIER_ENV=staging` can select the
staging profile when appropriate. `SITE_ADDRESS`, `HTTP_PORT`, and `HTTPS_PORT` configure the
local Caddy stack and are not required by Railway.

Railway may provide `DATABASE_URL` with a plain `postgres://` or `postgresql://` scheme. The
application automatically normalizes either form to the installed Psycopg 3 SQLAlchemy driver.

Run migrations as a distinct deployment step before starting the new image:

```text
alembic upgrade head
```

After the Web service is healthy, configure the Telegram webhook and command menu once from the
Web service environment:

```text
flask --app wsgi:app telegram configure
```

The operation is idempotent. Run it again whenever `PUBLIC_BASE_URL`, `TELEGRAM_WEBHOOK_SECRET`,
the bot token or the supported Telegram commands change.

Only Web receives a public domain. Worker and Poller need outbound network access but no public
domain. The Poller still needs Redis while deliveries remain asynchronous, because it dispatches
durable delivery rows to the Celery worker after polling.

## Manual verification

Run the poller once from an environment with production variables:

```text
flask --app wsgi:app poll-reviews
```

The command prints `status`, `apps_processed`, `reviews_discovered`, and `failures`, persists the
same counters with start/finish timestamps in `polling_executions`, and returns non-zero only for
an unexpected job-level failure. Individual app/provider failures are recorded and do not stop
unrelated apps.
