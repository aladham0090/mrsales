# Mr.Sales — Architecture (Working Document)

Resolved design decisions for the backend foundation. The authoritative
specification is `Project_Build.txt`; this document records **decisions taken
where the spec left latitude**, so future agents do not re-litigate them.

Scope of this document: Phases 1–7 (backend). Flutter customer app, store web
frontend, and live WhatsApp/speech providers are out of scope.

---

## 1. Layering (non-negotiable, Section 1 / 21)

```
route (transport only)  ->  service (business rules)  ->  repository (data access)  ->  SQLAlchemy  ->  PostgreSQL
```

Hard rules enforced by review and by tests:

- Routes never import a `Session`/`AsyncSession`, never touch models' attributes
  for business decisions, and never compute money.
- Repositories never make authorization decisions; they *require* the tenant
  scope as an explicit argument so they cannot be called tenant-blind.
- Services never build raw SQL strings. All queries are SQLAlchemy Core/ORM
  constructs with bound parameters.
- No module in `app/api/` imports from `app/database/`, other than the
  dependency-injection wiring in `app/dependencies.py`.

## 2. Async choice

Fully async stack: `asyncpg` + SQLAlchemy 2.0 async ORM + FastAPI async routes.
One `AsyncSession` per request, provided by `app/dependencies.py`. The session is
committed by the service layer at the end of a use case, never by a repository
(repositories `flush()` only). This keeps the transaction boundary owned by the
use case, which is what Section 32 requires.

## 3. Tenancy enforcement (Section 3 / 29)

Tenant scope is **never** read from the request body, query string, or path when
it identifies the acting tenant. It is derived from the JWT.

Three-layer defense:

1. **Route dependency** resolves an `AuthContext` from the token.
2. **Service** passes `store_id` from that context into every repository call.
3. **Repository** adds `WHERE store_id = :store_id` to every tenant-owned query,
   including single-row fetches by primary key.

Consequence: a store user requesting another store's product ID gets `404`
(not `403`) from tenant-scoped `get` calls, because the row is invisible within
their scope. We deliberately prefer 404 here — returning 403 would confirm that
the ID exists, which is an enumeration oracle. Where the resource is known to
exist but the *action* is disallowed by role, we return 403.

## 4. Identity separation (Section 6)

This is a security boundary, not a convenience.

- `users` holds credentials only. A `users` row may link to a `store_users` row,
  a `customers` row, both, or neither.
- Every JWT carries a `ctx` claim that is exactly one of `customer` or
  `store_user`. There is no token that carries both.
- Two distinct login endpoints issue two distinct token families:
  - `POST /api/v1/auth/customer/login` -> `ctx=customer`, carries `customer_id`.
  - `POST /api/v1/auth/store/login` -> `ctx=store_user`, carries `store_id` + `role`.
- `require_customer()` rejects a `store_user` token with 403 and vice versa,
  even when both identities belong to the same human being.
- Refresh tokens carry the same `ctx` and can only mint an access token in the
  same context. A refresh token cannot be used to change context.
- A store owner buying from their own store logs in through the customer flow
  and is treated as an ordinary customer. No special-casing anywhere.

## 5. Roles and permissions (Section 8 / 29)

Roles: `PLATFORM_ADMIN`, `STORE_OWNER`, `STORE_MANAGER`, `STORE_EMPLOYEE`, `CUSTOMER`.

Authorization is permission-based, not role-string-comparison-based. A single
table in `app/core/permissions.py` maps role -> permission set; route
dependencies require a *permission*. Adding a role never requires editing routes.

| Permission | OWNER | MANAGER | EMPLOYEE | PLATFORM_ADMIN |
|---|---|---|---|---|
| `store:manage` | x | | | x |
| `store_user:manage` | x | | | x |
| `product:read` | x | x | x | x |
| `product:write` | x | x | | x |
| `product:delete` | x | x | | x |
| `location:write` | x | x | | x |
| `discount:write` | x | x | | x |
| `delivery:write` | x | | | x |
| `order:read` | x | x | x | x |
| `order:update_status` | x | x | x | x |
| `report:read` | x | x | | x |
| `subscription:manage` | x | | | x |
| `platform:manage_stores` | | | | x |

Store status is checked in addition to role: any write to tenant-owned data
requires the store to be `ACTIVE`. A `SUSPENDED`/`DEACTIVATED`/
`PENDING_VERIFICATION` store is read-only (Section 48).

## 6. ERD

```
users 1--0..1 customers
users 1--0..n store_users        n..1 stores
stores 1--n products             1--n product_images
stores 1--n store_locations
stores 1--n discounts            0..1 products  (product_id nullable = store-wide)
stores 1--0..1 store_delivery_settings
stores 1--n orders               1--n order_items  n..1 products
stores 1--n subscriptions        n..1 subscription_plans
customers 1--n chat_sessions     1--n chat_messages
chat_sessions 1--n session_discount_steps  n..1 discounts / products
customers 1--n orders
users 1--n audit_logs (actor)    0..1 stores
```

All PKs are UUID (`uuid4`, app-generated so we never depend on a DB extension).
All timestamps are `TIMESTAMP WITH TIME ZONE`, always written in UTC.
All money is `NUMERIC(12, 2)`; never float. Percentages are `NUMERIC(5, 2)`.

Soft deletion: `deleted_at` on products; `is_active` on tenant entities;
`deactivated_at` on stores. Physical deletion is not exposed to store users
(Section 1.13, Section 49).

## 7. Pricing rules (Section 9 / 12 / 46) — the decisions that mattered most

The spec at Section 9 says the discount is "added by adding the discount rate
from discount table where product.store_id = store_id at the checkout cart",
while also demanding the system "define exactly which discount applies when
multiple discounts exist". Read literally as *summing* every matching row, a
store with three 40% discounts would produce a negative price, which Section 12
explicitly forbids ("fixed discount cannot create invalid negative prices").
Resolution — deterministic single-discount selection per line, never stacked:

1. Candidate discounts for a line = active, in-window (`start_at <= now < end_at`),
   not usage-exhausted, and either `product_id == line.product_id` (product-specific)
   or `product_id IS NULL` (store-wide) for the line's store.
2. **Product-specific beats store-wide**, always, even if store-wide is larger.
   Rationale: the more specific store configuration is the more deliberate one.
3. Within the same specificity tier, pick the largest actual money benefit for
   the customer; ties break by earliest `start_at`, then by `id`, so the result is
   fully deterministic and reproducible in tests.
4. A session ladder step (Section 12) overrides the selected base discount **only
   if it yields a larger benefit** to the customer. A customer never loses a
   better standing discount by negotiating.
5. Per-line discount is clamped so a line total can never go below zero.

Formula, computed only in `PricingService`:

```
line_gross      = unit_price_snapshot * quantity
line_discount   = min(computed_discount, line_gross)      # never negative
line_total      = line_gross - line_discount
subtotal        = sum(line_gross)
discount_total  = sum(line_discount)
delivery_fee    = 0 if not enabled or not requested
                  else 0 if minimum_order_amount is met/exceeded on (subtotal - discount_total)
                  else configured delivery_fee
total           = subtotal - discount_total + delivery_fee
```

Rounding: half-up to 2 decimals at the *line* level, then sum. This keeps
`sum(line_total) == total - delivery_fee` exactly, so no reconciliation drift.

Delivery interpretation: `minimum_order_amount` is the threshold at/above which
delivery becomes **free**. Below it, the fee applies. (The alternative reading —
a minimum below which delivery is refused — is available via
`DeliveryService.is_order_eligible()` but is not enforced as a hard block,
because refusing an order is a harsher business decision than the spec states.)

Monetization never touches these numbers (Section 0).

## 8. Discount ladder (Section 12 / 24 / 26)

Store-owned config on `discounts`: `steps` (JSONB ordered list of values) and
`max_step` (index ceiling; the last step). Ladder state is **per session, per
product** in `session_discount_steps` — never written back onto the product or
the discount row as a permanent price change.

Service-enforced invariants in `DiscountService.advance_discount_step()`:

- advances exactly one index, never skips;
- never exceeds `max_step` (returns "at ceiling" instead of raising past it);
- **at most one escalation per (session, product)** — a second call returns the
  current step unchanged with `advanced=False`;
- the agent supplies no number, ever; it may only request "advance";
- every call writes an `audit_logs` row with session id, product id, previous
  step, new step, and the triggering context string.

The one-escalation-per-session-per-product rule is enforced by a DB unique
constraint on `(session_id, product_id)` plus an `escalation_count` check, so a
concurrent double tool-call cannot double-escalate.

## 9. Discount usage atomicity (Section 12)

`current_uses` is **never** read-check-write. Increment is a single statement:

```sql
UPDATE discounts SET current_uses = current_uses + 1
WHERE id = :id AND is_active
  AND (max_uses IS NULL OR current_uses < max_uses)
```

The service checks `rowcount`; `0` means the discount was exhausted and the
order fails. A DB `CHECK (max_uses IS NULL OR current_uses <= max_uses)`
constraint is the final line of defense. This runs inside the order transaction,
so a rolled-back order never consumes usage.

## 10. Order creation (Section 16 / 32 / 47)

Single transaction: validate customer -> validate store active -> lock/validate
products -> compute pricing via `PricingService` -> atomically consume discount
usage -> insert `orders` -> insert `order_items` -> write audit log -> commit.
Any failure rolls the whole thing back.

**Idempotency**: caller supplies `idempotency_key`. `orders` has
`UNIQUE (customer_id, idempotency_key)`. Flow: pre-check for an existing order
with that key and return it if found; otherwise insert and catch
`IntegrityError` on the unique constraint, then re-read and return the original
order. The catch matters — the pre-check alone loses the race between two
simultaneous retries. A duplicate never creates a second order and never
consumes a second discount use.

Client-submitted totals are ignored entirely. The request carries only
product ids and quantities; every money figure is recomputed server-side.

State machine (invalid transitions rejected):

```
PENDING   -> CONFIRMED, CANCELLED, FAILED
CONFIRMED -> PROCESSING, CANCELLED
PROCESSING-> OUT_FOR_DELIVERY, CANCELLED
OUT_FOR_DELIVERY -> DELIVERED, FAILED
DELIVERED, CANCELLED, FAILED -> terminal
```

## 11. Chat sessions (Section 14)

`expires_at` is server-set and server-enforced on every message. Inactivity
window is configurable (`CHAT_SESSION_INACTIVITY_MINUTES`, default 30); each
message slides `last_activity_at` and `expires_at` forward. A read of an expired
`ACTIVE` session transitions it to `EXPIRED` and rejects the write. A worker task
sweeps stale sessions; correctness does not depend on the worker running.

## 12. API envelope (Section 20)

Every response, success or failure, is wrapped:

```json
{"success": true,  "data": {...}, "message": null}
{"success": false, "data": null, "error": {"code": "PRODUCT_NOT_FOUND", "message": "..."}}
```

Implemented by centralized exception handlers in `app/core/exceptions.py` plus a
`SuccessResponse[T]` generic. FastAPI's default `{"detail": ...}` shape is
overridden for `HTTPException`, `RequestValidationError`, and unhandled
exceptions. Unhandled exceptions log a stack trace server-side with the request
id and return an opaque `INTERNAL_ERROR` to the client — never a traceback.

## 13. AI gateway (Section 23 / 24 / 42 / 43 / 45)

```
ChatService -> SalesAgent -> AIGateway -> LLMProvider (abstract)
                                       -> OpenAICompatibleProvider | MockLLMProvider
                   |
                   +-> ToolRegistry -> tool impls -> services -> repositories -> DB
```

- `LLMProvider` is an ABC with `generate(messages, tools, model_role) -> LLMResponse`.
  Selected by `LLM_PROVIDER` env var. `MockLLMProvider` is scripted and
  deterministic, so the whole agent loop is testable with no API key and no
  network.
- Model roles (Section 43): `FAST` (intent/extraction) and `REASONING` (sales
  conversation), mapped to concrete model names by config, so we do not use an
  expensive model for cheap work.
- Tool contracts are Pydantic models with strict validation
  (`extra="forbid"`). The LLM's arguments are untrusted input and are validated
  before any service call.
- **Authorization is never delegated to the LLM.** Every tool receives the
  server-side `AuthContext`; `customer_id`/`session_id` are injected from the
  authenticated session, not from LLM arguments. A tool cannot be talked into
  acting for another customer.
- The LLM receives no DB credentials and no SQL surface.
- `advance_discount_step(product_id, reason)` takes **no** numeric input.
- Rate limiting (Section 42) in Redis via a fixed-window counter script:
  per-customer/minute, per-customer/day, per-session total, plus a global
  circuit breaker keyed on error rate/spend. All thresholds come from config and
  are overridable at runtime through Redis keys, so they change without a
  redeploy. Unverified/new customers get a tighter tier. A limit hit returns a
  friendly message and logs; it never crashes the session.
- Retrieval (Section 44) is hybrid behind `ProductRetriever`: deterministic SQL
  for price/stock/active/discount facts, with a keyword-search implementation
  now and a pgvector-backed semantic path stubbed behind the same interface.

## 14. Testing strategy (Section 37)

`pytest` + `pytest-asyncio` + `httpx.ASGITransport`. Layers mirror
`tests/{unit,integration,api,security}`.

- **unit**: pricing math, discount selection, ladder invariants, order state
  machine. Pure and deterministic, no DB.
- **integration**: real Postgres in Docker, per-test transaction rollback;
  order-creation transactionality, idempotency race, atomic discount usage.
- **api**: full ASGI app, envelope shape, status codes.
- **security**: cross-store rejection, identity-separation (customer token on
  store route and vice versa), role restrictions, expired session.

Mandatory cases from Section 37 are all present; see the test list in the
handoff report.

## 15. Deliberate deferrals

Recorded so they are not mistaken for oversights:

- Real WhatsApp/STT/TTS providers: interfaces + stub implementations only
  (Phase 10). The gateway compiles and is tested against the stubs.
- pgvector embeddings: interface + keyword implementation; the semantic path is
  a stub.
- Payment capture: `PaymentProvider` interface only; orders do not take money.
- Stock/inventory decrement: the domain model in Sections 5–18 defines no stock
  quantity field on products, so no decrement is implemented. The agent
  therefore never asserts stock levels. Flagged for the architect.
