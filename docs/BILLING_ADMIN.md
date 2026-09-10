# Billing and admin

## Billing abstraction

```python
class BillingProvider(Protocol):
    def create_checkout(self, workspace, plan) -> str: ...
    def create_portal(self, workspace) -> str: ...
    def verify_webhook(self, request) -> BillingEvent: ...
```

Never make Lemon Squeezy/Stripe SDK objects part of domain entities.

## Default billing candidate

**Lemon Squeezy** is the first candidate because a Merchant-of-Record model can simplify tax/compliance for a small SaaS.

Docs:

- https://docs.lemonsqueezy.com/guides/developer-guide
- https://docs.lemonsqueezy.com/help/products/subscriptions

Alternative:

- https://docs.stripe.com/billing/subscriptions/overview

Before launch verify:

- supported seller/business jurisdiction;
- payouts;
- current fees;
- VAT/tax handling;
- refund rules.

Record final selection in `PROGRESS.md`.

## Billing correctness

- Browser checkout success is not entitlement truth.
- Process signed provider webhooks.
- Store provider event IDs for idempotency.
- Run a periodic reconciliation job.
- Server enforces plan limits.

## Donations

Do not make donations the core business model.

If a `Support the project` option is desired, prefer a one-time/pay-what-you-want payment in the same billing system rather than introducing another provider.

## Internal admin

Keep it minimal and operational.

Can use Flask-Admin or protected internal views.

Admin needs:

### Users/workspaces

- email;
- plan;
- status;
- created date.

### Apps/connections

- package;
- connection health;
- last/next poll;
- sanitized last error.

### Destinations

- type;
- label;
- status;
- last success/error.

Never display a full webhook/token secret.

### Jobs/deliveries

- task/event ID;
- state;
- retry count;
- summarized error.

### Billing

- provider customer/subscription IDs;
- plan;
- status.

## Admin actions

Allowed:

```text
Retry delivery
Force poll
Disable destination
Suspend workspace/user
```

Every privileged mutation goes to `audit_logs`.

Production admin should require MFA and must not be exposed as an unauthenticated “secret URL”.
