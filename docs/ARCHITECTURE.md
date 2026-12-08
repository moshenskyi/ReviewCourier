# Architecture

## Style

**Modular monolith** deployed as multiple process roles from the same codebase:

```text
web
worker
poller (finite cron execution)
```

PostgreSQL is the source of truth.

## Runtime flow

```text
User
  ↓
Flask web app
  ├── PostgreSQL
  ├── Google OAuth / Slack OAuth
  └── Billing provider

Railway cron (configurable UTC schedule)
  ↓
Standalone poller + PostgreSQL advisory lock
  ↓
Google Play API
  ↓
normalize/upsert
  ↓
PostgreSQL notification event
  ↓
Redis
  ↓
Delivery worker
  ├── optional Playwright renderer
  ├── Slack
  ├── Discord
  ├── Telegram
  ├── Email
  └── Generic Webhook
  ↓
delivery status → PostgreSQL
```

## Suggested repository

```text
reviewcourier/
├── app/
│   ├── __init__.py
│   ├── config.py
│   ├── extensions.py
│   ├── auth/
│   ├── workspaces/
│   ├── apps/
│   ├── reviews/
│   ├── providers/
│   │   └── google_play/
│   ├── destinations/
│   ├── rendering/
│   ├── billing/
│   ├── admin/
│   ├── tasks/
│   ├── templates/
│   └── static/
├── migrations/
├── tests/
├── docker/
├── docs/
├── Dockerfile
├── docker-compose.yml
├── pyproject.toml
├── .env.example
├── AGENTS.md
└── PROGRESS.md
```

## Core domain objects

### NormalizedReview

```python
@dataclass
class NormalizedReview:
    provider: str
    external_id: str
    app_id: UUID
    title: str | None
    body: str
    rating: int
    author_name: str | None
    locale: str | None
    country: str | None
    app_version_name: str | None
    app_version_code: str | None
    device: str | None
    provider_created_at: datetime | None
    provider_updated_at: datetime | None
```

Raw provider payload may be retained separately for debugging/audit under retention policy, but domain logic uses normalized fields.

## Tables

### users

```text
id UUID
email
password_hash nullable
email_verified_at
timezone
created_at
updated_at
```

### workspaces

```text
id
name
owner_user_id
created_at
```

### workspace_members

```text
workspace_id
user_id
role: owner/member
```

### provider_connections

```text
id
workspace_id
provider
encrypted_access_data
status
last_error_code
last_error_message
created_at
updated_at
```

### apps

```text
id
workspace_id
provider_connection_id
provider
package_name
display_name
status
poll_frequency_minutes
last_polled_at
next_poll_at
poll_lease_token nullable
poll_lease_expires_at nullable
created_at
updated_at
```

Unique:

```text
(workspace_id, provider, package_name)
```

### reviews

```text
id
app_id
provider
external_id
rating
title
body
author_name
locale
country
app_version_name
app_version_code
device
provider_created_at
provider_updated_at
content_hash
raw_payload JSONB
first_seen_at
last_seen_at
created_at
updated_at
```

Unique:

```text
(app_id, provider, external_id)
```

### destinations

```text
id
workspace_id
type
label
encrypted_config JSONB
status
last_success_at
last_error_at
created_at
updated_at
```

### app_destination_rules

```text
id
app_id
destination_id
enabled
min_rating
max_rating
notify_edits
delivery_mode
digest_time_local
created_at
updated_at
```

### notification_events

```text
id
app_id
review_id nullable
event_type
content_hash
revision_key
payload JSONB
created_at
```

### deliveries

```text
id
event_id nullable
destination_id
status
attempt_count
last_attempt_at
provider_message_id nullable
error_code nullable
error_message nullable
created_at
updated_at
```

### subscriptions

```text
workspace_id
provider
provider_customer_id
provider_subscription_id
plan
status
current_period_end
updated_at
```

### audit_logs

```text
actor_user_id
workspace_id
action
target_type
target_id
metadata JSONB
created_at
```

## Indexes

At minimum consider:

```text
apps(status, next_poll_at)
reviews(app_id, provider_updated_at)
notification_events(created_at)
deliveries(destination_id, created_at)
deliveries(status, last_attempt_at)
```

Measure before adding speculative indexes.

## Transaction boundaries

Important flows should be transactional where possible:

- review upsert + event creation;
- connect/disconnect state changes;
- delivery attempt state update;
- billing event processing.

External network calls generally occur outside long-running DB transactions.

## Rendering

Renderer input is a safe DTO, not an ORM model.

```text
ReviewCardData
→ Jinja template
→ Chromium
→ image
```

Generated card is optional presentation. Text delivery must still work if renderer fails.

## Direct Google Play MCP

The separate [Google Play MCP slice](GOOGLE_PLAY_MCP.md) runs as a local, trusted-operator stdio
CLI role from this monolith. It reuses encrypted workspace credentials, fetches reviews directly
from Google without touching stored review/event/delivery tables, and returns transient results.
External operations execute in the CLI process, never Flask requests. There is no hosted MCP
endpoint. Public replies require exact target/text confirmation on the local controlling terminal.
