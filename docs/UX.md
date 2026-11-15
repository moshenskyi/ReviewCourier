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
5. Filters.
6. Pricing.
7. Security/permissions.
8. FAQ.
9. Footer/legal.

Add a daily digest preview after the feature ships following the first release.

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

The first release sends one message per matching new or edited review after polling.
The delivery-rule controls below are planned. Daily digest selection, digest time and timezone
controls are deferred until after the first release.

```text
Ratings
[x] 1★
[x] 2★
[x] 3★
[x] 4★
[x] 5★

[x] Notify about edited reviews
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

## Slack and email notifications

Slack uses a review card with a rating-colored border, bold app/title, gold stars and a numeric
rating. A new/edited/test label identifies the notification. Dates and optional version/language
use smaller secondary context, while the review body preserves its paragraphs and line breaks.
An escaped top-level fallback serves notifications and assistive clients. Long content shows a
visible excerpt marker while the complete review stays stored. Native literal text elements
prevent review content from adding mentions, rich formatting or links.

Email uses a light, restrained, responsive review card with readable multiline content and the
same metadata, plus a complete plain-text alternative. Subjects identify the app and new, edited
or test notification. Both formats explicitly label edited reviews and their latest change date;
tests identify themselves as sample reviews. Missing optional metadata is omitted.

## Review card

Telegram's Milestone 6 presentation is one review-card image per individual-review or test
notification, with an empty caption. Cards contain the full review and its identifying details.
Use a consistent width and adapt the height to keep the full review readable. Show “Edited review”
and the latest review-change date for edited-review notifications.

Card delivery is best effort. Rendering failures and content beyond bounded image dimensions use
one readable text-fallback message. Explicit image-format or size rejection also falls back to
text. If the review exceeds one text message, show a clearly marked excerpt. Delivery history
distinguishes image delivery from text fallback with a sanitized reason and treats successful
fallback as delivered. Live Telegram delivery and phone-readability acceptance remain pending.

### Example card

```text
┌──────────────────────────────────────┐
│ Example App              14 Nov 2026 │
│ Great customer service               │
│                                      │
│ ★★★★★  KDDid22                       │
│                                      │
│ Android | Version 2.4.1 | en-US      │
│                                      │
│ I had an excellent experience.       │
└──────────────────────────────────────┘
```

Render with HTML/CSS, Jinja2 and a Playwright screenshot.

Image-only Telegram deliveries have reduced review-text searchability and screen-reader access.
The complete review remains stored, and text-fallback deliveries provide readable review text.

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
