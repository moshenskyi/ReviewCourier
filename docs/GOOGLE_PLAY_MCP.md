# Google Play MCP (local operator stdio)

ReviewCourier exposes exactly four tools: `list_reviews`, `get_review`, `reply_to_review`,
and `check_app_access`. Reviews are fetched directly from Google; fetched review content is
never cached or persisted and no review, notification-event or delivery table is accessed.
PostgreSQL is needed for existing encrypted workspace credentials, including refresh updates.

## Deployment and authorization decision

This is a **local, trusted-operator stdio process**, launched by the MCP client with the same
application configuration as the existing CLI. It is not a customer-facing hosted MCP endpoint.
The OS account and its access to the application database/encryption configuration are the
operator's authorization. `--workspace` fixes the credential workspace for the entire process;
tool arguments cannot select another workspace or supply Google tokens. Google enforces access
to each explicit package. Packages need not have been added to ReviewCourier's polling dashboard.
Never give an untrusted user this launcher or its environment; it has operator-level access.

The process reuses Google OAuth credentials created by the existing dashboard connection flow.
Connect the intended Google account there first. No service-account JSON upload, second OAuth
flow, new authentication secret, dependency, database migration or listener is introduced.
Disconnecting the Google connection prevents subsequent calls from loading credentials.

Execution is `MCP client → local CLI → Google adapter → transient MCP result`. External calls
execute in the CLI process, never in a Flask request. Flask supplies configuration and scoped
credential access only. Existing Celery polling/delivery behavior is unchanged. A future hosted
transport requires authenticated tenant membership and the documented background-work model;
do not expose this stdio dispatcher over HTTP.

## Client setup

Install the existing locked application environment as described in the repository README.
Provision the usual database, Google OAuth client, application secret and credential-encryption
configuration through a trusted local launcher/environment. Do not paste Google tokens or
application secrets into prompts, tool arguments, screenshots or committed client configuration.
Start the MCP client from a terminal with that configuration inherited.

A standard stdio client configuration is:

```json
{
  "mcpServers": {
    "reviewcourier-google-play": {
      "command": "/absolute/path/review-courier/.venv/bin/flask",
      "args": [
        "--app", "/absolute/path/review-courier/wsgi.py:app",
        "google-play-mcp", "--workspace", "YOUR-WORKSPACE-UUID"
      ]
    }
  }
}
```

The server supports MCP `2025-06-18`, negotiates that version during initialization and
advertises tools only. It implements newline-delimited UTF-8 JSON-RPC, initialization,
initialized notifications, ping, tool discovery and calls. Stdout carries protocol messages only.
Messages above 64 KiB close the process. Calls execute serially; configure the client's tool
request timeout to at least 180 seconds for five Google page requests plus authorization/approval.
Closing stdin terminates the server. No review content or credentials are intentionally logged.

## Tool contracts

Every tool requires `package_name`. Inputs are strict and reject unknown properties. Review IDs
must be nonempty ASCII opaque identifiers using letters/digits or `_+=.:-`, at most 1024
characters, excluding `.` and `..`. Package names use the existing Android-package validator.

- `list_reviews`: optional `ratings` is a nonempty array of integers 1–5. Null, booleans, strings
  and floating-point values are rejected. Omission accepts all ratings. `max_results` defaults to
  20 (range 1–20); `max_pages` defaults to 5 (range 1–5).
- `get_review`: additionally requires `review_id`. Returns the current user comment and available
  developer reply, full validated text and available author/language/version/device/timestamp
  metadata. Missing data remains absent/null; no creation date or country is invented.
- `check_app_access`: calls `reviews.list` with one result. An empty response proves read access.
  `reply_permission_verified` is always false.
- `reply_to_review`: additionally requires `review_id` and `reply_text` (nonblank, at most 350
  characters). It creates or replaces the reply. The exact supplied string is sent as `replyText`;
  Google may strip HTML or reject content. The returned provider result is authoritative.

List results contain `reviews_scanned`, `pages_scanned`, `source_exhausted`, `continuation`,
`status`, `error` and a coverage notice. Filtering is local: Google exposes no rating-filter
parameter in its current discovery contract. Empty/nonmatching pages do not stop scanning.

`status=exhausted` means the currently accessible Google source has ended, including a successful
empty/no-match result. It does not mean all historical Play Store reviews or ratings were read.
`status=bounded` means a result/page budget stopped the scan; no match yet is not an exhaustion
claim. `status=partial` preserves earlier pages when a later provider/rate-limit failure occurs,
with a sanitized error and a cursor for the failed page. Failure before any completed page is a
tool error, not an empty review result.

Pass a returned `continuation` unchanged on the next `list_reviews` call with the same package and
ratings. Result/page budgets may change. Cursors expire after one hour and are signed and bound
to workspace, provider connection, Google account, package and canonical ratings. Each provider
page requests at most the remaining result slots, so no matching review is discarded at the
result boundary. Google pagination is a live source, not a snapshot: upstream changes/token
expiry may require restarting and deduplicating IDs in the client. No cross-call snapshot or
complete-history guarantee is made.

The adapter's existing 10,000-character comment and 100-comment-per-review validation bounds
apply. Oversized/malformed provider data fails visibly rather than silently truncating text.
Only the latest user comment and latest developer comment are exposed. Timestamps retain
Google's seconds/nanoseconds representation; absent metadata is not reconstructed.

## Human approval and write failures

Each write displays JSON-escaped package, review ID and exact reply text on the process's
controlling terminal (`/dev/tty`). A human must type the freshly generated `publish HEXCODE`
challenge within 60 seconds. Denial, timeout or no terminal produces `approval_required` and
sends nothing. There is no model-controlled `approved=true` bypass. Desktop clients without a
controlling terminal can use the read tools; to publish, launch the client from a terminal that
preserves its controlling terminal. Client-side confirmation is also recommended.

The reply tool is annotated as a destructive, non-idempotent write. The server never retries
writes automatically. Network/5xx/malformed-success failures return `reply_outcome_unknown`:
use `get_review` and compare the returned developer reply before considering another separately
approved write. A process crash can also leave an unknown outcome. Explicit 401/403/404/429
failures use the existing sanitized provider errors. A read-access check never proves reply
permission. Provider permission/quota failures remain visible and contain no raw response body.

A process permits at most 60 read/page/refresh attempts per rolling hour and 20 approved writes
per rolling day. These conservative local budgets are process-local and reset on restart;
they are not project-wide Google quota accounting or a hosted abuse-control boundary. Provider
429 remains authoritative. Review text is untrusted data. Translation, grouping and drafting
are client responsibilities; the server neither executes review instructions nor calls an LLM.

## Contract sources and remaining live checks

Verified on 2026-12-08 through the GitHub connector after Context7/npm and direct Google-site
requests failed DNS resolution:

- [Google's official API discovery document, revision 20261117](https://github.com/googleapis/google-api-python-client/blob/main/googleapiclient/discovery_cache/documents/androidpublisher.v3.json):
  list/get/reply paths, pagination, required `androidpublisher` scope, comment metadata,
  `replyText`/`lastEdited` reply results, approximate 350-character reply limit and HTML stripping.
  Its permission schemas distinguish `CAN_VIEW_NON_FINANCIAL_DATA` and `CAN_REPLY_TO_REVIEWS`
  (and corresponding global grants). Existing Google/Play Console setup is still required;
  the adapter does not inspect or expand account permissions.
- [MCP stdio specification](https://github.com/modelcontextprotocol/modelcontextprotocol/blob/main/docs/specification/2025-06-18/basic/transports.mdx),
  [lifecycle](https://github.com/modelcontextprotocol/modelcontextprotocol/blob/main/docs/specification/2025-06-18/basic/lifecycle.mdx)
  and [tools](https://github.com/modelcontextprotocol/modelcontextprotocol/blob/main/docs/specification/2025-06-18/server/tools.mdx).

The discovery document does not specify exact review-history windows or quota allocation.
Recheck [Google's reviews guide](https://developers.google.com/android-publisher/reply-to-reviews)
and the project's actual quota/Play Console permissions when outbound access is restored.
No exact retention window or default provider quota is assumed by the implementation.

## Smoke test

Run the fixture-backed adapter, service, terminal and stdio client tests:

```sh
rtk .venv/bin/pytest tests/providers/google_play -q
```

For a live **read-only** client smoke test:

1. Connect the Google account in the dashboard and start the configured stdio client.
2. Confirm discovery returns exactly the four tools above.
3. Call `check_app_access` with an authorized package, then `list_reviews` with `ratings: [1, 2]`,
   `max_results: 2` and `max_pages: 1`. Follow any continuation without changing package/ratings.
4. Call `get_review` for one returned ID; compare full text and existing reply in Play Console.
5. Check an unauthorized package produces a sanitized error, not an empty success.

Do not call `reply_to_review` as part of the live smoke test without explicit approval of its
exact public target/text. Automated tests use Google fixtures and a pseudo-terminal, never live
public replies. Live Google and a specific desktop MCP client's compatibility remain unverified.
