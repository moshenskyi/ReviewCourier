# Product specification

## Product

**Working name:** ReviewCourier

Audience:

- indie Android developers;
- small mobile teams;
- agencies with a small number of apps.

Primary job:

> Stop opening Play Console just to discover whether new user feedback appeared.

## MVP

Required:

- account signup/login;
- one workspace abstraction;
- Google Play OAuth connection;
- package/app verification;
- review polling;
- new + edited review detection;
- filters by rating and available locale/country metadata;
- individual new/edited review notifications;
- destinations:
  - Slack;
  - Discord;
  - Telegram;
  - Email;
  - Generic Webhook;
- test notification;
- delivery history;
- connection-health states;
- basic plans/billing;
- minimal internal admin.

## Non-goals for MVP

- daily digest, deferred until after the first release;
- Apple App Store;
- AI sentiment/summaries;
- suggested/automatic replies;
- Play Store publishing;
- ASO tooling;
- complicated RBAC;
- mobile client;
- business-intelligence suite.

## Delivery modes

The first release sends one message per matching new or edited review to each connected
destination after polling. Daily digest aggregation and scheduling are planned after release.

Polling-frequency options remain a pricing hypothesis:

```text
Daily polling
Hourly          paid
15 minutes      higher paid tier / later validation
```

Do not promise true realtime while the source itself is polled.

## Filters

Per app → destination rule:

- enabled;
- min/max stars;
- notify new reviews;
- notify edited reviews;
- locale/country when available;
- digest vs individual delivery after the first release.

## Product principles

- First setup must take minutes, not require a developer to read API docs.
- Each integration gets a connection wizard and test button.
- Failure states must explain what the user can do next.
- A plain-text review remains available even if image rendering fails.
- Pricing should be understandable without calculating “flows” or per-destination multipliers.

## Pricing hypothesis

This is a hypothesis, not market-validated pricing.

```text
FREE
$0
1 app
1 destination
individual review notifications
7-day delivery history

INDIE
$7–9 / month
3–5 apps
all destination types
hourly polling
filters
edited-review alerts
90-day delivery history

PRO
$19 / month
15–20 apps
15-minute polling
multiple destinations
team members
longer history
```

Prefer simple app-count limits over charging for every route.

## Positioning

Avoid positioning as merely “Google Play → Telegram”.

Preferred direction:

> **The simplest review inbox for indie mobile teams.**

Near-term differentiators:

- clean onboarding;
- beautiful optional review cards;
- multiple destinations without per-route pricing;
- useful daily digests after the first release;
- transparent pricing;
- excellent webhook support.

Future differentiation:

```text
Release 2.8.1 published
→ negative reviews spike
→ repeated keywords/crash complaints
→ affected app version/device signals
→ create GitHub/Linear/Jira issue
```
