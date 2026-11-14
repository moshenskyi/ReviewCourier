# Security baseline

Security is part of MVP correctness, not a later “hardening” phase.

## Threat model highlights

The service handles:

- OAuth access/refresh credentials;
- Slack/Discord webhook credentials;
- Telegram identifiers and platform bot credentials;
- email addresses;
- app review content;
- billing identifiers;
- custom outbound webhook URLs.

Primary risks:

- SQL/command/template injection;
- XSS/CSRF;
- stolen OAuth/webhook secrets;
- SSRF through custom webhooks;
- broken tenant isolation;
- replayed/forged webhooks;
- brute-force/auth abuse;
- secret leakage in logs/CI;
- vulnerable dependencies/containers.

## 1. Injection prevention

### SQL injection

- Use SQLAlchemy bound parameters/ORM.
- Never concatenate user input into SQL.
- Raw SQL is allowed only when necessary and must use bound parameters.
- Dynamic sort/filter fields must come from an allowlist, never directly from request strings.

### Command injection

- Avoid shell commands.
- Never use `shell=True` with user/provider input.
- If a subprocess is necessary, pass an argument array and fixed executable.
- Review text/package names must never become shell fragments.

### Template injection

- Users cannot upload or edit Jinja templates in MVP.
- Never call `render_template_string()` on user-controlled content.
- Review text is data, never template source.

### JSON/deserialization

- Parse expected JSON into validated schemas.
- Do not use `pickle`, unsafe YAML loaders, or arbitrary object deserialization for external data.

## 2. XSS and output safety

Review text is untrusted.

- Keep Jinja autoescape enabled.
- Escape provider-specific Markdown/HTML.
- Do not mark review text as `safe`.
- Disable/limit Discord mentions (`@everyone`, roles, users).
- Sanitize/escape Slack/Telegram formatting.
- Set reasonable length limits before rendering.

Recommended browser headers:

```text
Content-Security-Policy
Strict-Transport-Security
X-Content-Type-Options: nosniff
Referrer-Policy
Permissions-Policy
```

Prefer a nonce/hash-based CSP if inline JS becomes necessary.

## 3. CSRF and sessions

- Browser state-changing requests require CSRF protection.
- Cookies:
  - `Secure`;
  - `HttpOnly`;
  - `SameSite=Lax` by default.
- Rotate session identifiers after login/privilege changes.
- Logout invalidates the session.
- Admin should support/require MFA before production operations.

## 4. Authentication

Passwords:

- Argon2id via `argon2-cffi`;
- never reversible encryption;
- reasonable login rate limits;
- generic login/reset errors to reduce account enumeration.

Email verification is required before sensitive integration setup or billing.

Password-reset tokens must:

- be random;
- be single-use;
- expire;
- never be stored in plaintext when a hash is sufficient.

Password reset uses a 30-minute challenge with a SHA-256 token digest and one active
challenge per user. A domain-separated HMAC of a random challenge UUID produces the same
pseudorandom token for email retries. PostgreSQL and Celery store the digest and issue ID,
respectively. The worker uses the configured `PUBLIC_BASE_URL` and the existing Resend
adapter, with a stable idempotency key and at most four persisted attempts. Expired,
superseded, consumed and already-sent challenges are skipped.

Reset links carry the token in a URL fragment. A same-origin script clears the fragment and
places the token in the CSRF-protected form body. Opening a reset link requires JavaScript.
Reset pages use `Cache-Control: no-store` and `Referrer-Policy: no-referrer`. Request forms
return the same confirmation for known and unknown accounts and enqueue only an issue UUID.
Redis-backed limits allow five requests per IP per hour, three per normalized email per hour
and ten reset submissions per IP per minute. Email limit keys are HMAC digests.

Reset issuance, consumption and login verification serialize through the user row. Password
updates and challenge consumption commit together. Successful resets increment the user's
session version, revoke older login/remember identities and preserve email-verification status.
Existing UUID-only sessions remain valid at version zero. Migration `0009_password_reset`
preserves users and passwords on rollback. A deployment rolling back to the older session
loader must rotate `SECRET_KEY` to preserve session revocation.

## 5. OAuth security

For Google/Slack:

- HTTPS only in production;
- exact redirect URI;
- random, short-lived `state`;
- PKCE where provider/flow supports it;
- least-privilege scopes;
- validate provider identity/account response;
- revoke/delete stored credentials on disconnect when possible.

Do not ask customers to paste private service-account keys as the normal Google Play flow.

## 6. Secret handling

Secrets include:

- OAuth refresh/access data;
- Slack/Discord webhook URLs;
- Telegram platform bot token;
- billing webhook/API secrets;
- email provider credentials;
- custom webhook signing secrets;
- application encryption key.

Rules:

- never commit secrets;
- `.env` only for local development and ignored by Git;
- production secrets come from deployment secret/environment facilities;
- encrypt customer/provider credentials at application level before DB storage;
- keep the master encryption key outside PostgreSQL;
- use authenticated encryption (e.g. AES-GCM/Fernet-equivalent design);
- support key versioning so rotation is possible;
- redact secrets from logs/errors/admin;
- never send full secrets back to the browser after initial save.

CI must run secret scanning (`gitleaks` or equivalent).

## 7. Tenant isolation

Every user-owned object belongs to a workspace.

Authorization rule:

```text
request user
→ workspace membership
→ object.workspace_id
```

- Never load an object by public `id` alone and assume ownership.
- Repository methods for tenant data should require `workspace_id`.
- Add tests that user A cannot read/update/delete user B resources.
- Admin bypass must be explicit and audited.

Use unguessable UUIDs, but do not treat UUIDs as authorization.

## 8. Generic webhook SSRF protection

Before public launch, custom webhook delivery must:

- require `https://`;
- reject localhost/loopback;
- reject RFC1918/private/link-local ranges;
- reject cloud metadata addresses;
- resolve DNS and validate every resolved IP;
- protect against DNS rebinding;
- not follow redirects into blocked/private ranges;
- use strict timeout;
- limit response body size;
- limit redirects or disable them;
- rate-limit repeated failures.

Do not allow arbitrary custom ports unless there is a product reason.

The generic webhook adapter validates all DNS answers per attempt and pins the TCP connection
to a validated public IP, while preserving the hostname for verified TLS/SNI. It excludes IPv6
transition ranges and Azure's platform address in addition to non-global IP ranges. It uses
direct connections, fixed port 443, five-second socket timeouts and zero response-body reads.
The delivery task has a 20-second soft limit and a 25-second hard limit, including DNS lookup.
Redirect responses fail without another request. Four persisted attempts bound automatic
failure retries, after which the destination needs attention.

## 9. Incoming webhook security

For Telegram/billing/etc.:

- validate provider signature/secret where supported;
- enforce body-size limits;
- parse only expected content type;
- prevent replay where provider timestamp/id allows it;
- store processed event IDs for idempotency;
- return fast and enqueue expensive work.

Billing entitlement must not be granted based only on browser redirect success.

## 10. Rate limiting / abuse

Rate-limit at minimum:

- login;
- password reset;
- signup verification resend;
- manual `Sync now`;
- destination test;
- connect-code generation;
- webhook endpoint anomalies.

Use Redis-backed limits when multi-process.

## 11. Data minimization and retention

Store only what the product needs.

- Keep raw provider payload only if it helps debugging/product functionality.
- Document retention for reviews/delivery logs.
- Support account/workspace deletion.
- Remove encrypted credentials immediately on disconnect/deletion.
- Do not store payment card details; leave that to the billing provider.

## 12. Logging and observability

Never log:

- Authorization headers;
- OAuth tokens;
- webhook URLs;
- cookies/session IDs;
- password/reset tokens;
- full billing secrets.

Errors shown in UI are sanitized.

Use correlation/request/task IDs that are not secrets.

## 13. Dependency and supply-chain security

CI:

- pinned/locked dependencies;
- `pip-audit`;
- secret scan;
- dependency update bot;
- fail on known critical/high vulnerabilities unless explicitly accepted.

Container:

- minimal base;
- run app as non-root;
- no unnecessary packages;
- patch/rebuild regularly;
- do not bake secrets into image layers.

## 14. Database and infrastructure

- PostgreSQL/Redis are not exposed publicly.
- TLS termination at reverse proxy.
- Firewall exposes only required ports.
- DB user gets only required privileges.
- Backups encrypted in transit/at rest and stored off-VPS.
- Restore procedure is tested.

## 15. Security review checklist for each feature

Ask:

1. What inputs are attacker-controlled?
2. Is input validated and output encoded?
3. Does authorization scope by workspace?
4. Are any secrets created/read/logged?
5. Can this feature make network requests to user-controlled URLs?
6. Can retry duplicate money/messages/state?
7. Does it add a dependency?
8. What happens if the provider sends malformed/replayed data?
9. What data is retained and how is it deleted?
10. What test proves the important security boundary?
