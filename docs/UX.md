# Website and UX

## Visual direction

Developer SaaS aesthetic:

- dark-first with proper light theme;
- restrained borders and whitespace;
- no heavy “AI startup” gradients;
- recognizable provider icons;
- review content is the hero;
- accessible status labels (icon + text, not color alone).

## Landing

Hero:

```text
Your app reviews,
where your team already works.

Google Play reviews delivered to Slack, Discord,
Telegram, email or your own webhook.

[Start free] [See demo]
```

Show a real-looking review notification/card in the hero.

Sections:

1. Hero.
2. Integrations.
3. How it works.
4. Review-card preview.
5. Daily digest preview.
6. Filters.
7. Pricing.
8. Security/permissions.
9. FAQ.
10. Footer/legal.

## Onboarding wizard

```text
1. Create account
2. Connect Google Play
3. Add app
4. Connect destination
5. Configure delivery
6. Send test
7. Done
```

Every step has:

- one clear primary CTA;
- back action;
- progress indicator;
- inline error;
- short help link.

## Google Play screen

```text
Connect Google Play

Read reviews from apps you manage in Google Play Console.

[ Connect with Google ]

We only request access required for the configured integration.
```

After OAuth:

```text
Google account connected ✓

Package name
[ com.example.app ]

[ Verify app ]
```

## Destinations

```text
Slack      [Connect]
Discord    [Connect]
Telegram   [Connect]
Email      [Connect]
Webhook    [Connect]
```

Connected state:

```text
Slack
✓ Connected to #app-reviews

[Test] [Change] [Disconnect]
```

## Delivery settings

```text
Frequency
(•) Daily digest
( ) Hourly          PRO
( ) Every 15 min    PRO

Ratings
[x] 1★
[x] 2★
[x] 3★
[x] 4★
[x] 5★

[x] Notify about edited reviews

Digest time
[ 09:00 ]

Timezone
[ Europe/Kyiv ▼ ]
```

## Dashboard navigation

```text
Overview
Apps
Destinations
Deliveries
Billing
Settings
```

## Overview

```text
Apps connected        3
Destinations          4
Reviews last 7 days  82
Failed deliveries     1
```

Recent activity must include actionable connection failures.

## App card

```text
My App
com.example.app

Google Play       Connected
Last sync         12 min ago
Next sync         tomorrow 09:12
Reviews / 7 days  14

[Settings] [Sync now]
```

`Sync now` is rate-limited.

## Delivery history

```text
Time | App | Review | Destination | Status
```

Statuses:

```text
Delivered
Retrying
Failed
Filtered
```

Detail page may show sanitized payload/error metadata, never secrets.

## Review card

Image rendering is optional.

Example:

```text
┌──────────────────────────────────────┐
│ Great customer service      9/5/2026 │
│                                      │
│ ★★★★★  KDDid22                       │
│                                      │
│ Android | Version 2.4.1 | USA        │
│                                      │
│ I had an excellent experience...    │
└──────────────────────────────────────┘
```

Use:

- HTML/CSS;
- Jinja2;
- Playwright screenshot.

Always accompany/retain searchable accessible text.

## Empty states

Bad:

```text
No data
```

Good:

```text
No apps connected yet.

Connect your first Google Play app to start receiving reviews.

[Connect Google Play]
```

## Public pages

Required before paid launch:

```text
/
 /pricing
 /login
 /signup
 /privacy
 /terms
 /security
 /contact
```

Optional later:

```text
/docs
/status
/changelog
```
