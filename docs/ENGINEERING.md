# Engineering and clean-code rules

## Architectural style

Use a **modular monolith with ports/adapters**.

Suggested dependency direction:

```text
web/routes ─┐
celery/tasks├──> application/services ───> domain
cron/CLI ───┤
adapters ───┘             │
                          └──> repositories/ports
                                  ↑
                         infrastructure adapters
```

The domain must not import:

- Flask;
- Celery;
- Slack/Telegram/Discord SDKs;
- Google API response classes;
- SQLAlchemy session globals.

Pragmatism is allowed, but provider/framework types must stop at boundaries.

## Module layout

```text
app/
├── auth/
├── workspaces/
├── apps/
├── reviews/
├── providers/google_play/
├── destinations/
├── rendering/
├── billing/
├── admin/
├── tasks/
├── templates/
└── static/
```

Within a business module prefer:

```text
domain.py
models.py
service.py
repository.py
routes.py
schemas.py
```

Only create files that have a real responsibility; do not generate empty “clean architecture” layers.

## Route rules

Routes/controllers:

- parse and validate request;
- authorize;
- call an application service;
- translate result to HTTP/HTML.

Routes must not contain:

- raw SQL;
- provider API orchestration;
- long business workflows;
- secret handling;
- cron polling orchestration.

## Service rules

Application services own use-case orchestration and transaction boundaries.

Good:

```python
connect_google_play(...)
add_app(...)
poll_app(...)
create_destination(...)
deliver_event(...)
```

Avoid generic `Manager`, `Helper`, `Utils`, or god services.

## Repository rules

- SQLAlchemy queries live in repositories or narrowly scoped persistence code.
- Always scope tenant-owned queries by `workspace_id`.
- Prefer explicit query methods over leaking a Session everywhere.
- Use DB uniqueness constraints for idempotency, not just in-memory checks.

## Integration rules

External systems implement ports/protocols:

```python
class ReviewProvider(Protocol): ...
class DestinationAdapter(Protocol): ...
class BillingProvider(Protocol): ...
class EmailProvider(Protocol): ...
class ReviewCardRenderer(Protocol): ...
```

Normalize provider data before it enters the domain.

## Error model

Have stable application errors, e.g.:

```text
ValidationError
ForbiddenError
NotFoundError
ConnectionNeedsAttention
RateLimited
TransientProviderError
PermanentProviderError
```

Do not leak provider stack traces to users.

## Functions/classes

- Keep functions cohesive.
- Prefer explicit data flow over hidden globals.
- Avoid boolean-parameter explosions; use config/value objects.
- Use dataclasses/Pydantic models for structured boundaries.
- Do not abstract after the first occurrence solely to remove duplication.
- Extract an abstraction when two or more real use cases share behavior and the abstraction has a clear name.

## Naming

Names should express product concepts:

Good:

```text
poll_due_apps
NormalizedReview
DeliveryAttempt
DestinationRule
GooglePlayConnection
```

Avoid:

```text
do_work
process_data
CommonUtils
BaseManager
ThingService
```

## Time

- Store timestamps in UTC.
- Store an IANA timezone for user/workspace preferences.
- Convert to local time only for display and digest scheduling.
- Do not store naive datetimes.

## Idempotency

Required for:

- polling;
- review upsert;
- notification event creation;
- webhook handling;
- billing webhook processing;
- delivery retries as far as the destination supports it.

Use durable idempotency keys/unique constraints where possible.

## Testing boundaries

Unit-test domain logic without Flask/Celery.

Integration-test:

- repositories against PostgreSQL;
- provider adapters against fixtures/mocks;
- Celery tasks with provider boundaries mocked;
- critical end-to-end path.

## Change discipline

- One feature ≠ one unrelated refactor.
- Schema changes require Alembic migrations.
- Avoid breaking migration reversibility without documenting why.
- No silent architecture changes; record them in `PROGRESS.md` and update the relevant doc.
