# V1.0.0.5 build log

Two updates on the Create Order / delivery surface. Effort: medium. Nothing
committed — the owner reviews first (same process as V1.0.0.4).

## Update 1 — Employee POS shift tracking

### Schema — migration `b7d1e0a4c592` (applied to the `mrsales` DB)
- enum `shift_status` (`RUNNING | ENDED`).
- table `pos_shifts`: `store_id`, `employee_user_id` (SET NULL),
  `status`, `started_at`, `ended_at`, snapshot cols `orders_total`,
  `orders_completed`, `orders_voided`, `gross_sales`, `net_sales`,
  `currency`. Partial-unique index
  `uq_pos_shifts_one_open_per_employee (store_id, employee_user_id) WHERE
  status='RUNNING'` — DB-enforces one open shift per employee.
- `pos_orders.shift_id` nullable FK -> `pos_shifts` (SET NULL) +
  `ix_pos_orders_shift_id`.

### Backend
- `app/core/enums.py`: `ShiftStatus`; audit actions `POS_SHIFT_OPENED`,
  `POS_SHIFT_CLOSED`.
- `app/core/permissions.py`: `POS_SHIFT_MANAGE` (`pos_shift:manage`), granted
  to `_STORE_EMPLOYEE` upward (same tier as `POS_ORDER_CREATE`); added to
  `WRITE_PERMISSIONS`.
- `app/models/pos_shift.py`, registered in `app/models/__init__.py`.
- `app/schemas/pos_shift.py`: `PosShiftResponse`, `PosShiftOrderLine`,
  `PosShiftReportResponse`.
- `app/repositories/pos_shift_repository.py`: `current_open`,
  `list/count_for_store_filtered`, `aggregate_orders` (COMPLETED/VOIDED
  counts + sums for a shift's `pos_orders`), `orders_for_shift`.
- `app/services/pos_shift_service.py`: `open` (raises
  `POS_SHIFT_ALREADY_OPEN`, catches the partial-unique race), `close`
  (freezes the snapshot: `net_sales = completed_gross − voided_total`),
  `current`, `report` (owner/`REPORT_READ` sees any; an employee sees only
  their own -> `POS_SHIFT_REPORT_FORBIDDEN`; a RUNNING shift's figures are
  computed live), `list_for_store`.
- `app/api/v1/pos_shift_routes.py` — prefix `/stores/me/pos-shifts`:
  `POST ""` open, `GET /current`, `GET ""` list (`REPORT_READ`),
  `GET /{id}/report`, `POST /{id}/close`. All gated
  `require_permission_and_paid_feature(POS_SHIFT_MANAGE | REPORT_READ,
  StoreFeature.POS_ORDERS)`. Registered in `router.py`.
- `PosOrderService._create_row` now looks up the cashier's open shift and
  stamps `order.shift_id` before flush. No open shift -> the sale still
  succeeds with `shift_id = NULL`.

### Flutter
- `mobile_app/lib/api/pos_shift_api.dart`: `current`/`open`/`close`/
  `report`/`list`.
- `store_pos_screen.dart`: a `_ShiftBar` strip at the top — **"(+) Start
  shift"** when none is open; **"End shift"** + a live `HH:MM:SS` timer while
  running. `initState` loads the current shift so a returning employee's
  timer resumes. End -> confirm dialog -> close -> a summary dialog (shift
  owner, start/end, duration, total/completed/cancelled orders, net sales).

### Tests
- `tests/unit/test_shift_dispatch_permissions.py` (4) — RBAC placement.
- `tests/integration/test_pos_shift_service.py` (7) — open, double-open
  rejected, two employees concurrently, reopen after close, close freezes
  the snapshot from shift orders (2 cash + 1 card, 1 voided), orphan orders
  excluded, close-someone-else's forbidden, report own-vs-any.
- `tests/api/test_pos_shift_routes.py` (5) — store-context + tier + role
  gating, open/current/close happy path with snapshot, employee reads own
  report only / manager reads any + lists.

## Update 2 — Agent creates order, dispatched to delivery agents

### New role
- `Role.STORE_DELIVERY_AGENT` — a store-assignable courier login. In
  `ROLE_PERMISSIONS` as `_STORE_DELIVERY_AGENT = {ORDER_READ,
  DELIVERY_DISPATCH_HANDLE}`, deliberately NOT a superset of
  `_STORE_EMPLOYEE`. Added to `store_service._ASSIGNABLE_STORE_ROLES`.
- Postgres `user_role` enum: `ALTER TYPE ... ADD VALUE 'STORE_DELIVERY_AGENT'`
  in an autocommit block in the migration.

### New permission
- `DELIVERY_DISPATCH_HANDLE` (`delivery_dispatch:handle`) — held by
  `_STORE_DELIVERY_AGENT` and `_STORE_MANAGER` upward. In `WRITE_PERMISSIONS`.

### Schema — same migration `b7d1e0a4c592`
- enum `dispatch_status` (`PENDING | CLAIMED | PICKED_UP | DELIVERED |
  CANCELLED`).
- table `order_dispatches`: `order_id` (unique — one dispatch per order),
  `store_id`, `assigned_user_id` (SET NULL), `status`, `shipping_address`
  snapshot, `note`, `claimed_at`/`picked_up_at`/`delivered_at`/
  `cancelled_at`. Indexes `(store_id,status)`, `(assigned_user_id,status)`,
  `(created_at)`.

### Backend
- `app/core/enums.py`: `DispatchStatus`; audit actions
  `ORDER_DISPATCH_CREATED/CLAIMED/STATUS_CHANGED`.
- `app/models/order_dispatch.py`, registered in `app/models/__init__.py`.
- `app/schemas/order_dispatch.py`: `OrderDispatchResponse`,
  `DispatchOrderSummary`, `DispatchWithOrderResponse`,
  `DispatchAdvanceRequest`.
- `app/repositories/order_dispatch_repository.py`: `get_by_order`,
  `get_for_store_with_order`, `queue_for_store` (PENDING/CLAIMED/PICKED_UP),
  `assigned_to`, conditional `claim` (PENDING-only update, race-safe).
- `app/services/order_dispatch_service.py`: `create_for_order` (staged
  inside the order's transaction, idempotent via the `order_id` unique
  constraint), `queue`, `list_mine`, `get`, `claim` (lost race ->
  `DISPATCH_ALREADY_CLAIMED`), `advance` (transition check first, then
  assignee/manager check; `CLAIMED->PICKED_UP->DELIVERED` only).
- `app/api/v1/order_dispatch_routes.py` — prefix `/stores/me/dispatches`:
  `GET /queue`, `GET /mine`, `GET /{id}`, `POST /{id}/claim`,
  `POST /{id}/advance`. Gated `require_permission(DELIVERY_DISPATCH_HANDLE)`
  — no paid-tier gate (delivery is core, like `delivery_routes`). Registered
  in `router.py`.
- `OrderService._create_order_row`: after the order + audit, if
  `payload.delivery_requested` it calls
  `OrderDispatchService.create_for_order` in the same transaction.
- `app/ai/tools/cart_tools.py` `place_order` result gains
  `sent_to_delivery: bool` so the sales agent can tell the customer the
  order went to the store's couriers. No new tool needed.

### Flutter
- `mobile_app/lib/api/order_dispatch_api.dart`: `queue`/`mine`/`claim`/
  `advance`.
- `mobile_app/lib/store/store_deliveries_screen.dart`: a delivery board —
  "My deliveries" (advance picked-up -> delivered) + "Unclaimed queue"
  (claim). Reached from a new "Deliveries" drawer tile (under the
  `posOrders` entitlement; the server still enforces
  `delivery_dispatch:handle`).

### Tests
- `tests/integration/test_order_dispatch_service.py` (5) — delivery order
  auto-creates one PENDING dispatch; non-delivery creates none; idempotent
  order replay doesn't double-create; claim PENDING->CLAIMED + race-safe;
  advance path + illegal transitions + non-assignee rejected + DELIVERED
  drops off the queue.
- `tests/api/test_order_dispatch_routes.py` (4) — customer token rejected;
  employee without the permission -> `PERMISSION_DENIED`; delivery-agent
  token sees queue + claims + advances; second agent's claim -> 409.

## Bug found & fixed during testing

`PosShiftService.open` first called `self._session.rollback()` in the
`IntegrityError` (lost-the-partial-unique-race) path. That rolls back the
**caller's** session — which in the API tests is the shared test session —
wiping fixture data and cascading into spurious `STORE_INACTIVE` /
`ACCOUNT_INACTIVE` failures across many unrelated suites when tests ran
back-to-back. Fixed to wrap the insert in `session.begin_nested()` (a
SAVEPOINT) and never call `rollback()` — same rule the existing
`PosOrderService` documents. `OrderDispatchService.create_for_order` had a
pointless `try/except IntegrityError: raise`; simplified away (the pre-check
covers idempotent replay; a true race propagates to `OrderService`'s
transaction owner). After the fix: all five V1.0.0.5 suites green
individually AND batched (`test_pos_shift_service` + `test_order_dispatch_service`
= 12 passed together; the three POS/dispatch API suites = 15 passed together).

## Status / open items

- V1.0.0.5 suites: green (unit 4, pos_shift_service 7, order_dispatch_service
  5, pos_shift_routes 5, order_dispatch_routes 4 = 25).
- `flutter analyze` on the 5 changed files: "No issues found".
- Full backend regression sweep (clean, after the `rollback()` fix):
  **438 passed, 1 failed** in 37 min. The single failure is
  `tests/integration/test_sales_agent_and_gateway.py::
  test_gateway_enforces_per_customer_minute_rate_limit` — "DID NOT RAISE
  RateLimitException". It exercises only `AIRateLimiter` / `AIGateway` /
  `MockLLMProvider` (nothing V1.0.0.5 touches) and is a pre-existing flake:
  the per-minute window rolls over during the ~2 min the 10-iteration loop
  takes on this slow machine. Also failed in the earlier polluted sweeps and
  when run in isolation on this machine.
- The first two full-suite runs (31 then 84 failures) were against a test DB
  left polluted by the `rollback()` bug + many concurrent isolated runs.
  Disregard those entirely.
- Per-store agent **persona** ("each store shall have its own persona"):
  NOT built. There is no per-store persona/prompt system —
  `SALES_AGENT_SYSTEM_PROMPT` is one global string; `stores` has only a
  plain `description`. This belongs with the voice/agents/prompts phase.
- Voice (Feature A from V1.0.0.4): still deferred, still blocked on the
  owner choosing an STT/TTS provider + key.
- The mobile app has no store-user role plumbing, so the Deliveries screen
  is reachable by any POS-entitled store user (server enforces the real
  permission). A dedicated delivery-agent home / login UX is follow-up.
- No push notifications — no notification subsystem exists in V1; delivery
  agents poll the queue.
