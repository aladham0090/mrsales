# V1.0.0.5 — Employee shifts + agent-to-delivery dispatch

Effort: medium. Two updates, both extend the V1.0.0.4 POS/Create-Order surface.

## Owner decisions (answered 2026-08-31)

1. **Delivery agent** = a new store-user role `STORE_DELIVERY_AGENT` (own login,
   lowest permission tier, below `STORE_EMPLOYEE`).
2. **"Send order to delivery agents"** = auto-create one `OrderDispatch` row
   (status `PENDING`) whenever a customer order that needs delivery is placed;
   the store's active delivery agents see a queue and claim/accept. No
   auto-assignment to a specific person.
3. **Shift scope** = POS-only for this update. The report counts `pos_orders`
   created inside the shift window; delivery work is not in the shift report yet.
4. **Shift rules** = anyone with `pos_order:create` (employee tier and up) can
   open **their own** shift; at most one `RUNNING` shift per employee at a time;
   multiple employees can each have one open concurrently; the store owner sees
   all shifts and their reports.

## Codebase facts that constrain this

- No notification/push subsystem exists anywhere. "Send to delivery agents"
  is therefore a queryable **dispatch record**, not a push.
- RBAC is permission-based (`app/core/permissions.py`); a new role is a
  single change to the `Role` enum + `ROLE_PERMISSIONS` map + the DB
  `user_role` enum (Postgres native enum, needs `ALTER TYPE ... ADD VALUE`).
- POS lives in its own tables (`pos_orders`, `pos_order_items`,
  `store_cash_movements`); customer orders in `orders`. They never mix.
- `pos_orders.cashier_user_id` already records who rang a sale — the shift
  report joins on that + `created_at BETWEEN shift.started_at AND
  coalesce(shift.ended_at, now())`.
- Migration head is `a4c9e7f2b108`. New migration chains after it.
- Strict layering: route -> service -> repository -> SQLAlchemy. Services own
  the transaction (`commit`); repositories only `flush`.
- Paid-tier gating: POS is already `require_permission_and_paid_feature(
  POS_ORDER_CREATE, StoreFeature.POS_ORDERS)`. Shifts ride the same gate.

## Update 1 — Employee shift tracking

### Schema (migration adds)
- enum `shift_status` = `RUNNING | ENDED`.
- table `pos_shifts`:
  - `id` uuid pk, `store_id` fk stores CASCADE, `employee_user_id` fk users
    SET NULL (report survives staff leaving), `status shift_status` default
    `RUNNING`, `started_at` timestamptz not null, `ended_at` timestamptz null.
  - snapshot columns filled on close: `orders_total int`, `orders_completed
    int`, `orders_voided int`, `gross_sales numeric(12,2)`,
    `net_sales numeric(12,2)` (completed minus voided), `currency char(3)`.
  - partial unique index `uq_pos_shifts_one_open_per_employee` on
    `(store_id, employee_user_id) WHERE status = 'RUNNING'` — DB-enforces the
    "one open shift per employee" rule.
  - indexes: `(store_id, status)`, `(store_id, started_at)`.
- `pos_orders` gets nullable `shift_id` fk `pos_shifts` SET NULL — stamped at
  ring-up time with the cashier's currently-open shift (if any), so the
  report is an indexed lookup, not a time-range scan. Time range stays the
  fallback for orders rung with no shift open.

### New Permission
- `POS_SHIFT_MANAGE = "pos_shift:manage"` — open/close **your own** shift.
  Granted to `_STORE_EMPLOYEE` upward (same tier as `POS_ORDER_CREATE`).
  Added to `WRITE_PERMISSIONS` (needs an ACTIVE store).
- Report reads reuse existing `REPORT_READ` (manager+/owner) so the owner
  can see every employee's shift; an employee can always read **their own**
  open/last shift via the manage permission.

### Enums / audit
- `ShiftStatus` in `app/core/enums.py`.
- `AuditAction`: `POS_SHIFT_OPENED`, `POS_SHIFT_CLOSED`.
- `CashMovementSource` unaffected (shifts don't move cash).

### Service — `PosShiftService`
- `open(auth)` -> creates a `RUNNING` shift for `auth.user_id`; raises
  `BusinessRuleException` `POS_SHIFT_ALREADY_OPEN` on the partial-unique
  IntegrityError.
- `close(auth, shift_id)` -> loads the caller's own `RUNNING` shift,
  aggregates `pos_orders` where `shift_id = :id` (COMPLETED count+sum,
  VOIDED count+sum, total rows), writes the snapshot columns, sets
  `status=ENDED`, `ended_at=now()`, audits, commits. Returns the closed row.
- `current(auth)` -> the caller's open shift or `None`.
- `report(auth, shift_id)` -> one shift's full report (snapshot + the list of
  its POS orders). Requires the shift belong to the caller's store; if the
  caller lacks `REPORT_READ` they may only read a shift whose
  `employee_user_id == auth.user_id`.
- `list_for_store(auth, ...)` -> paged, `REPORT_READ` only; filters by
  employee, status, date range.
- Wiring into ring-up: `PosOrderService._create_row` looks up
  `PosShiftRepository.current_open(store_id, auth.user_id)` and sets
  `order.shift_id` before flush. No hard dependency — a sale with no open
  shift still succeeds.

### Routes — `app/api/v1/pos_shift_routes.py`, prefix `/stores/me/pos-shifts`
- `POST ""` open — `POS_SHIFT_MANAGE` + paid `POS_ORDERS`.
- `POST /{id}/close` close — same gate.
- `GET /current` — same gate.
- `GET ""` list — `REPORT_READ` + paid.
- `GET /{id}/report` — `POS_SHIFT_MANAGE` + paid (service does the
  own-vs-any check).
- Registered in `app/api/v1/router.py`.

### Flutter
- `mobile_app/lib/api/pos_shift_api.dart` — open/close/current/report DTOs.
- `store_pos_screen.dart`: a header control that is **(+) Start shift** when
  `current` is null and **End shift + running timer (HH:MM:SS)** when a shift
  is open. On end -> confirm dialog -> call close -> show a summary sheet
  (start time, duration, total orders, completed, cancelled, net sales,
  shift owner = current user's name).
- Screen loads `current` in `initState` so a returning employee sees their
  timer still running.
- (Owner-facing list/report screen: minimal — a "Shifts" tile in the drawer
  behind `REPORT_READ`, listing recent shifts, tap for the report. Kept
  small for medium effort.)

## Update 2 — Agent creates order, dispatches to delivery agents

### New Role
- `Role.STORE_DELIVERY_AGENT = "STORE_DELIVERY_AGENT"`.
- `ROLE_PERMISSIONS`: a new `_STORE_DELIVERY_AGENT` frozenset holding only
  `Permission.ORDER_READ` + the new `DELIVERY_DISPATCH_HANDLE` (see below).
  It is **not** a superset of `_STORE_EMPLOYEE`.
- Postgres `user_role` enum: `ALTER TYPE user_role ADD VALUE
  'STORE_DELIVERY_AGENT'` (must run outside a txn block / be its own
  migration step — alembic `op.execute` with autocommit).

### New Permission
- `DELIVERY_DISPATCH_HANDLE = "delivery_dispatch:handle"` — view the store's
  dispatch queue, claim a dispatch, mark it picked-up / delivered. Held by
  `_STORE_DELIVERY_AGENT`, `_STORE_MANAGER` (managers can see the board),
  and up. In `WRITE_PERMISSIONS`.

### Schema (same migration or a second one — second, to keep concerns clean)
- enum `dispatch_status` = `PENDING | CLAIMED | PICKED_UP | DELIVERED | CANCELLED`.
- table `order_dispatches`:
  - `id` uuid pk, `order_id` fk orders CASCADE **unique** (one dispatch per
    order), `store_id` fk stores CASCADE, `status dispatch_status` default
    `PENDING`, `assigned_user_id` fk users SET NULL null (the delivery agent
    who claimed it), `claimed_at`, `picked_up_at`, `delivered_at`,
    `cancelled_at` timestamptz null, `shipping_address` text null (snapshot
    from the order), `note` text null.
  - indexes: `(store_id, status)`, `(assigned_user_id, status)`,
    `(created_at)`.

### Enums / audit
- `DispatchStatus` in `app/core/enums.py`.
- `AuditAction`: `ORDER_DISPATCH_CREATED`, `ORDER_DISPATCH_CLAIMED`,
  `ORDER_DISPATCH_STATUS_CHANGED`.

### Service — `OrderDispatchService`
- `create_for_order(session, order, *, actor_user_id)` — called from inside
  `OrderService._create_order_row` **after** the order row is flushed and
  **only when the order needs delivery**. "Needs delivery" =
  `order.delivery_fee > 0` OR the store's `StoreDeliverySettings.enabled`
  and delivery was requested — simplest robust signal available:
  `payload.delivery_requested is True`. Creates the `PENDING` dispatch,
  snapshots `shipping_address`, audits. Runs in the order's transaction so a
  failed order leaves no dispatch. Idempotent via the `order_id` unique
  constraint (a retried order create replays the same order and skips).
- `queue(auth)` — the store's `PENDING`/`CLAIMED` dispatches (delivery agents
  + managers). `DELIVERY_DISPATCH_HANDLE`.
- `claim(auth, dispatch_id)` — `PENDING -> CLAIMED`, `assigned_user_id =
  auth.user_id`, `claimed_at = now()`. Conditional update; a lost race gets
  `DISPATCH_ALREADY_CLAIMED`.
- `advance(auth, dispatch_id, to_status)` — `CLAIMED -> PICKED_UP ->
  DELIVERED`; only the assignee (or a manager) may advance; illegal
  transitions raise `BusinessRuleException`.
- `list_mine(auth)` — the caller's assigned dispatches.

### Routes — `app/api/v1/order_dispatch_routes.py`, prefix
`/stores/me/dispatches`
- `GET /queue` — `DELIVERY_DISPATCH_HANDLE`.
- `GET /mine` — `DELIVERY_DISPATCH_HANDLE`.
- `POST /{id}/claim` — `DELIVERY_DISPATCH_HANDLE`.
- `POST /{id}/advance` body `{to_status}` — `DELIVERY_DISPATCH_HANDLE`.
- `GET /{id}` — `DELIVERY_DISPATCH_HANDLE` or `ORDER_READ` (store staff).
- No paid-tier gate — delivery is core, not a paid add-on (matches the
  existing `delivery_routes` which use `DELIVERY_WRITE` with no tier gate).
- Registered in `router.py`.

### AI agent tie-in
- `app/ai/tools/cart_tools.py` `place_order` already routes through
  `OrderService.create_order`. Because the dispatch is created inside
  `create_order` for any delivery order, **the agent needs no new tool** —
  placing a delivery order automatically produces the dispatch. The agent's
  reply can mention "your order has been sent to the store for delivery".
  (Optionally add a `dispatch` block to the tool result so the agent can
  confirm it explicitly — low cost, do it.)

### Flutter
- `mobile_app/lib/api/order_dispatch_api.dart`.
- A **delivery-agent home**: if `AuthState.role == STORE_DELIVERY_AGENT`, the
  store shell shows a "Deliveries" screen — the queue (claimable) + "My
  deliveries" (advance buttons). Minimal Material list UI.
- `auth_state.dart` already exposes the role; add a `isDeliveryAgent` getter
  and route to the deliveries screen from the store drawer / home.

## Test plan (medium — cover the money/rule-critical paths)

Backend (pytest, Docker Postgres):
- `tests/unit/test_pos_shift_permissions.py` — role→permission matrix for
  `POS_SHIFT_MANAGE`, `DELIVERY_DISPATCH_HANDLE`; new role holds the right
  minimal set and NOT `POS_ORDER_CREATE`.
- `tests/integration/test_pos_shift_service.py` — open; second open by same
  employee -> `POS_SHIFT_ALREADY_OPEN`; two different employees open
  concurrently -> both OK; ring up 3 POS orders (2 cash complete, 1 card
  pending) + void 1, close -> snapshot counts/sums correct; orders rung with
  no open shift are excluded.
- `tests/integration/test_order_dispatch_service.py` — placing a delivery
  order creates one PENDING dispatch; a non-delivery order creates none;
  idempotent order replay doesn't double-create; claim moves PENDING->CLAIMED
  and is race-safe; advance path CLAIMED->PICKED_UP->DELIVERED; illegal jump
  rejected; non-assignee agent cannot advance.
- `tests/api/test_pos_shift_routes.py` — open/current/close/report happy
  path; employee can read own report, not a colleague's; manager can read
  any; free tier -> `SUBSCRIPTION_REQUIRED`.
- `tests/api/test_order_dispatch_routes.py` — delivery-agent token can hit
  the queue and claim; an employee token without the permission gets
  `PERMISSION_DENIED`; a customer token gets `STORE_CONTEXT_REQUIRED`.
- Regression sweep: full suite must stay green.

Flutter: `flutter analyze` clean; manual smoke of the shift timer + a
delivery-agent claim in the running web app.

## Build order

1. Enums + permissions + new role (no DB yet) — unit-testable immediately.
2. Migration `b#######_add_pos_shifts_and_order_dispatches` (or two
   migrations). Apply to the running `mrsales` DB.
3. Models: `PosShift`, `OrderDispatch`; `pos_orders.shift_id` column;
   register in `app/models/__init__.py`.
4. Repositories, schemas, services, routes for shifts.
5. Repositories, schemas, services, routes for dispatches; wire into
   `OrderService._create_order_row` and the `place_order` tool result.
6. Tests, then regression sweep.
7. Flutter API clients + screens; `flutter analyze`.
8. Update `04_build_log.md` and the memory file. **Do not commit** — owner
   reviews first (matches the V1.0.0.4 process).

## Open items / not in scope

- Per-store agent **persona** (the "each store shall have its own persona"
  point) is NOT built and was never built in V1.0.0.4. It belongs with the
  voice/agents/prompts phase. Flagged to the owner.
- Voice (Feature A) still deferred, still blocked on an STT/TTS provider+key.
- No push notifications for dispatch (no notification subsystem exists);
  delivery agents poll the queue. A real push layer is future work.
