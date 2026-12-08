# MCP-001 — Implement direct Google Play review tools

Status: Planned; not implemented. GitHub issue creation is pending repository/network access.
Created: 2026-12-08
Plan: [Roadmap — Google Play MCP](../ROADMAP.md#google-play-mcp)

## Goal

Allow an MCP client to read available Google Play reviews, filter them by rating and publish
an explicitly approved developer reply. Fetch review content directly from Google Play API;
do not depend on ReviewCourier's incomplete stored review history or persist fetched reviews.
This is a separate planned slice, not a change to the current release milestone.

## Tool contract

All tools require an explicit `package_name` and an authenticated, authorized Google connection.

| Tool | Behavior |
|---|---|
| `list_reviews` | Fetch available reviews with bounded pagination and optional `ratings`, such as `[1]` or `[1, 2, 3]`. |
| `get_review` | Fetch a review by its Google review ID, including the available developer reply. |
| `reply_to_review` | Publish or update the exact, explicitly approved reply for a Google review ID. |
| `check_app_access` | Check review-read access for the supplied package; an empty review list is a successful check. |

- An omitted `ratings` accepts all ratings. When provided, require a non-empty array of integers
  from 1 through 5; reject booleans, strings and out-of-range values.
- Filter by `starRating` after retrieving Google pages unless current official documentation
  establishes a supported server-side filter. Filtering must continue across pages within the
  request budget, including when a page contains no matching reviews.
- Define bounded page/result limits and a resumable continuation contract. Return how many
  reviews/pages were scanned, whether the available source was exhausted, and continuation
  information when work remains. Do not discard matching reviews at result-limit boundaries.
- Distinguish no matching reviews from denied access, unavailable data and partial results.
  Source exhaustion means the currently API-accessible set, not all historical Play Store reviews.
- Return review IDs, text, rating, available timestamps, language/version metadata and developer
  replies. Do not invent absent metadata or completeness guarantees.
- `check_app_access` proves review-read access only; do not claim it verifies reply permissions.
- Translation, thematic grouping and reply drafting belong to the MCP client using returned
  data. A review may have multiple themes; no server-side LLM dependency is required.

## Implementation tasks

- [ ] Verify current official Google documentation for review list/get/reply methods, scopes,
  Play Console permissions, pagination, quotas, history availability and reply constraints.
  Earlier documentation requests failed; these details are not yet verified.
- [ ] Select and document the smallest MCP transport/authentication model for the intended
  deployment. Review data must not require our database; authentication/credential storage is
  a separate concern. Reuse encrypted workspace credentials if hosted in ReviewCourier, or
  secure local authorization if a local client is selected. Never pass Google tokens to the LLM.
- [ ] Reuse and extend the existing Google Play adapter, token-refresh and sanitized-error
  handling; expose only the four agreed tools with validated inputs and bounded outputs.
- [ ] Preserve modular-monolith boundaries. If hosted, run external review operations through
  the existing background-work model; document the MCP result flow before implementation.
  Do not silently introduce external polling/delivery in Flask web requests.
- [ ] Enforce package/connection authorization and workspace isolation for hosted access.
  Require explicit user approval of the exact reply and target before publication; mark the
  tool as a write operation and avoid blind retries after ambiguous provider acceptance.
- [ ] Treat review text as untrusted data; do not follow instructions embedded in reviews.
  Keep credentials and review content out of operational logs; bound requests and rate-limit use.
- [ ] Add focused adapter/MCP contract tests and a documented client setup and smoke-test path.

## Acceptance criteria

- [ ] All four tools work with Google fixtures and do not query or write stored review/event/
  delivery data. No review backfill, review migration or review cache is required.
- [ ] Rating tests cover omitted/single/multiple ratings, invalid values, no matches, matching
  reviews on later pages, bounded partial results and continuation without skipped matches.
- [ ] Read tests cover full text, optional metadata, developer replies, empty lists and explicit
  source-coverage reporting. No complete-history or store-wide-rating claim is made.
- [ ] Security/error tests cover invalid package/review IDs, unauthorized access, tenant isolation
  where applicable, expired/revoked tokens, denied reply permissions, 429 and provider failures.
- [ ] Reply tests verify the approved target/text, publish/update behavior, validation and
  ambiguous failure handling. A live smoke test must not publish an unapproved public reply.
- [ ] MCP client smoke tests, relevant tests/lint/type checks and setup documentation pass.

## Out of scope

Stored review search/history, trend persistence, delivery history, automated replies,
server-side AI, app discovery/listing, releases/rollouts, store listings, purchases/subscriptions,
Android vitals and App Store Connect.
