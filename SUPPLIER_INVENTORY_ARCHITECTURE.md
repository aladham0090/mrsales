# Supplier & Inventory Module — Architecture Proposal (Approved, ready to build)

**Status: decisions locked in on 2026-08-24. Building now.** Original open
questions from §7 are answered inline below (§7 kept as a record, each item
marked RESOLVED). One new architectural fork was discovered while designing
the reporting-AI request and is called out in §8 — reviewed against the
codebase and resolved without needing to come back to you, per your
standing instruction to only interrupt for real business decisions.

Source request: `V1.0.0.1.txt` — professional supplier tables (id, name,
products, PO, total cost per PO, amount paid, remaining amount, due dates,
price per quantity, total quantity, etc.) plus Odoo-grade inventory/supplier
reporting.

This is a **proposal**, not yet implemented. Nothing in this document has
been coded. It follows the conventions already established in
`ARCHITECTURE.md`: layered access (route -> service -> repository -> DB),
strict tenant scoping via `store_id`, `NUMERIC` for all money, atomic
single-statement counters with a DB `CHECK` as the last line of defense,
and an `audit_logs` row on every state-changing action.

---

## 1. Scope of this pass

In scope:
- Suppliers as first-class, store-scoped entities.
- Products gain real stock tracking (currently: **no stock field exists at
  all** — see `app/models/product.py`. Any quantity can be sold forever).
- Purchase orders (PO) from a store to a supplier, with a payment lifecycle
  (total cost, amount paid, remaining amount, due dates) and a receiving
  workflow that is the *only* way stock increases.
- Cost price per product (distinct from sell price) so margin reporting is
  possible.
- Inventory + supplier reporting endpoints, matching the existing
  `report_service.py` pattern (deterministic SQL aggregates, AI never
  computes these numbers).

Out of scope for this pass (flagged, not forgotten):
- Multi-warehouse / multi-location stock (stores already have
  `store_locations`, but this pass treats stock as one pool per store, not
  per location — matches current order/delivery model, which is also
  store-wide, not location-scoped).
- Supplier-side portal/login. Suppliers are managed *by* the store; they do
  not authenticate into the system in this pass.
- Automatic reordering (reorder point is stored, but no automatic PO
  generation).
- Partial receiving reconciliation across multiple partial deliveries beyond
  the simple "received quantity so far" running total described below.

---

## 2. New enums (`app/core/enums.py`)

```python
class PurchaseOrderStatus(StrEnum):
    DRAFT = "DRAFT"                # editable, not yet sent to supplier
    SENT = "SENT"                  # sent, awaiting delivery
    PARTIALLY_RECEIVED = "PARTIALLY_RECEIVED"
    RECEIVED = "RECEIVED"          # fully received, terminal
    CANCELLED = "CANCELLED"        # terminal


class PurchaseOrderPaymentStatus(StrEnum):
    UNPAID = "UNPAID"
    PARTIALLY_PAID = "PARTIALLY_PAID"
    PAID = "PAID"
    OVERDUE = "OVERDUE"            # derived: due_date passed and remaining > 0


class StockMovementReason(StrEnum):
    PURCHASE_RECEIVED = "PURCHASE_RECEIVED"   # +qty, from a PO receipt
    ORDER_SOLD = "ORDER_SOLD"                 # -qty, from a customer order
    MANUAL_ADJUSTMENT = "MANUAL_ADJUSTMENT"   # +/-qty, store owner correction
    RETURN_RESTOCK = "RETURN_RESTOCK"         # +qty, cancelled/returned order
```

New `AuditAction` entries: `SUPPLIER_CREATED`, `SUPPLIER_UPDATED`,
`SUPPLIER_DEACTIVATED`, `PURCHASE_ORDER_CREATED`, `PURCHASE_ORDER_SENT`,
`PURCHASE_ORDER_RECEIVED`, `PURCHASE_ORDER_CANCELLED`,
`PURCHASE_ORDER_PAYMENT_RECORDED`, `STOCK_ADJUSTED`.

New `Permission` entries (`app/core/permissions.py`), per the resolved
decision in §7.5:

```python
PURCHASE_ORDER_READ = "purchase_order:read"      # OWNER, MANAGER, EMPLOYEE, PLATFORM_ADMIN
PURCHASE_ORDER_MANAGE = "purchase_order:manage"  # OWNER, PLATFORM_ADMIN only — create/send/cancel/receive/pay
INVENTORY_ADJUST = "inventory:adjust"            # manual stock corrections — OWNER, MANAGER (same tier as product:write)
```

`suppliers` CRUD is gated by the existing `STORE_MANAGE` permission
(already `OWNER` + `PLATFORM_ADMIN` only in today's table — no new
permission needed). `PURCHASE_ORDER_MANAGE` joins `WRITE_PERMISSIONS` (so
the existing "store must be ACTIVE" check applies to it automatically);
`PURCHASE_ORDER_READ` and `INVENTORY_ADJUST`'s read side do not.

---

## 3. New tables

### 3.1 `suppliers`

Store-scoped, matches the `store_id` tenancy pattern used everywhere else.

| column | type | notes |
|---|---|---|
| `id` | UUID PK | app-generated uuid4 |
| `store_id` | UUID FK -> stores, `CASCADE` | tenant scope |
| `name` | String(200) | required |
| `contact_person` | String(200) | nullable |
| `phone` | String(32) | nullable |
| `email` | String(255) | nullable |
| `address` | Text | nullable |
| `payment_terms_days` | Integer | nullable; e.g. "net 30" -> 30 |
| `notes` | Text | nullable |
| `is_active` | Boolean | default True; soft-deactivate, never hard delete (matches product/store pattern) |
| `created_at`, `updated_at` | TimestampMixin | |

Constraints: `CHECK (payment_terms_days IS NULL OR payment_terms_days >= 0)`.
Index on `store_id`, and `(store_id, is_active)` matching the
`ix_products_store_active` pattern.

### 3.2 `product_suppliers` (link table — decision needed, see §6)

Links a product to the supplier(s) it can be purchased from, and records the
*current* cost price for that pairing (a PO snapshots its own price
independently — see §3.3 — so historical POs are never affected by a later
price change here).

| column | type | notes |
|---|---|---|
| `id` | UUID PK | |
| `product_id` | UUID FK -> products, `CASCADE` | |
| `supplier_id` | UUID FK -> suppliers, `CASCADE` | |
| `cost_price` | Numeric(12,2) | current purchase price from this supplier |
| `is_primary` | Boolean | default False; the supplier used when reordering without specifying one |
| `created_at`, `updated_at` | TimestampMixin | |

Constraint: `UNIQUE(product_id, supplier_id)` — no duplicate pairing.
`CHECK (cost_price >= 0)`.

*(If the one-supplier-per-product model is chosen instead — see §6 — this
table is dropped and `products` gains `supplier_id` + `cost_price` directly.)*

### 3.3 `purchase_orders`

The financial header record requested explicitly: total cost, amount paid,
remaining amount, due dates.

| column | type | notes |
|---|---|---|
| `id` | UUID PK | |
| `store_id` | UUID FK -> stores, `CASCADE` | tenant scope |
| `supplier_id` | UUID FK -> suppliers, `RESTRICT` | a supplier with POs can't be hard-deleted |
| `po_number` | String(32) | store-sequential, human-facing (e.g. `PO-000042`); `UNIQUE(store_id, po_number)` |
| `status` | Enum `PurchaseOrderStatus` | default `DRAFT` |
| `payment_status` | Enum `PurchaseOrderPaymentStatus` | default `UNPAID`, derived+cached (see §5) |
| `subtotal` | Numeric(12,2) | sum of line `total_cost`, computed server-side, never client-supplied |
| `tax_total` | Numeric(12,2) | default 0; itemized separately per Odoo convention |
| `total_cost` | Numeric(12,2) | `subtotal + tax_total` |
| `amount_paid` | Numeric(12,2) | default 0; **only mutated via `record_payment()`, never directly** |
| `remaining_amount` | Numeric(12,2) | generated column: `total_cost - amount_paid` (DB-computed, always consistent — see §5) |
| `due_date` | Date | nullable; when payment is due |
| `expected_delivery_date` | Date | nullable |
| `sent_at` | TimestampTZ | nullable; set when status -> SENT |
| `received_at` | TimestampTZ | nullable; set when status -> RECEIVED (fully) |
| `notes` | Text | nullable |
| `created_by_user_id` | UUID FK -> users | who created it, for audit |
| `created_at`, `updated_at` | TimestampMixin | |

Constraints:
- `CHECK (subtotal >= 0 AND tax_total >= 0 AND total_cost >= 0)`
- `CHECK (amount_paid >= 0 AND amount_paid <= total_cost)` — final line of
  defense against overpayment, same philosophy as the discount `current_uses`
  check.
- `CHECK (total_cost = subtotal + tax_total)`
- Index on `store_id`, `(store_id, status)`, `(store_id, supplier_id)`,
  `(store_id, due_date)` for the "upcoming/overdue payments" report.

### 3.4 `purchase_order_items`

Line items: price per quantity, total quantity — exactly as requested.

| column | type | notes |
|---|---|---|
| `id` | UUID PK | |
| `purchase_order_id` | UUID FK -> purchase_orders, `CASCADE` | |
| `product_id` | UUID FK -> products, `RESTRICT` | |
| `quantity_ordered` | Numeric(12,3) | matches `products.unit_quantity` precision |
| `quantity_received` | Numeric(12,3) | default 0; running total across partial receipts |
| `unit_cost` | Numeric(12,2) | **snapshotted at PO creation** — later cost changes on `product_suppliers` never rewrite history, same principle as `unit_price_snapshot` on `order_items` |
| `line_total` | Numeric(12,2) | `unit_cost * quantity_ordered`, computed server-side |

Constraints: `CHECK (quantity_ordered > 0)`,
`CHECK (quantity_received >= 0 AND quantity_received <= quantity_ordered)`,
`CHECK (unit_cost >= 0)`. Index on `purchase_order_id`, `product_id`.

### 3.5 `purchase_order_payments`

A ledger, not just a running total — so "amount paid" is auditable and
matches how real accounting/Odoo works (a single `amount_paid` column
without a ledger cannot answer "when was each payment made").

| column | type | notes |
|---|---|---|
| `id` | UUID PK | |
| `purchase_order_id` | UUID FK -> purchase_orders, `CASCADE` | |
| `amount` | Numeric(12,2) | |
| `paid_at` | TimestampTZ | server default now() |
| `method` | String(32) | nullable free text for v1 (cash/bank transfer/etc.) — no payment gateway integration in this pass, matches the existing `PaymentProvider` stub deferral |
| `recorded_by_user_id` | UUID FK -> users | |
| `notes` | Text | nullable |

`purchase_orders.amount_paid` is the sum of this table, maintained by the
service layer inside the same transaction that inserts a payment row (not a
DB trigger, to stay consistent with "services own the transaction boundary"
from `ARCHITECTURE.md` §2).

### 3.6 `stock_movements`

An audit ledger for every stock change, not just a bare counter on
`products`. This is what makes inventory reporting "professional" — you can
answer "why is stock at 40" by summing movements, not just trust a mutable
integer.

| column | type | notes |
|---|---|---|
| `id` | UUID PK | |
| `store_id` | UUID FK -> stores, `CASCADE` | tenant scope, denormalized for fast reporting queries (avoids a join to products for every report) |
| `product_id` | UUID FK -> products, `CASCADE` | |
| `quantity_delta` | Numeric(12,3) | positive or negative |
| `reason` | Enum `StockMovementReason` | |
| `reference_type` | String(32) | `"purchase_order"` \| `"order"` \| `"manual"` |
| `reference_id` | UUID | nullable; points at the PO or order that caused this |
| `resulting_quantity` | Numeric(12,3) | snapshot of `products.stock_quantity` *after* this movement — makes the ledger self-auditing without recomputation |
| `created_by_user_id` | UUID FK -> users | nullable (system-triggered movements from customer orders have no acting user) |
| `created_at` | TimestampTZ | server default now() |

Index on `(store_id, product_id, created_at)` for per-product history and
`(store_id, created_at)` for store-wide inventory reports.

### 3.7 `products` — new columns

| column | type | notes |
|---|---|---|
| `stock_quantity` | Numeric(12,3) | default 0; **the only place current stock lives** |
| `low_stock_threshold` | Numeric(12,3) | nullable; below this, reporting flags "low stock" |
| `reorder_point` | Numeric(12,3) | nullable; below this, reporting suggests a PO |
| `track_inventory` | Boolean | default True; **escape hatch** — a store that doesn't want stock enforcement for a given product (e.g. made-to-order items) sets this False, and the order flow skips stock checks entirely for it |

`CHECK (stock_quantity >= 0)` — enforced the same way `current_uses` is:
the decrement is a single atomic `UPDATE ... WHERE stock_quantity >=
:qty`, the service checks `rowcount`, and this constraint is the last line
of defense against a race slipping through.

---

## 4. Service layer

New services, mirroring existing structure (`app/services/`,
`app/repositories/`):

- **`SupplierService`** / `SupplierRepository` — CRUD, tenant-scoped,
  `store:manage`-gated (same permission tier as `store_user:manage`, since
  suppliers are store configuration, not day-to-day operations) for
  write, `product:read`-equivalent for read.
- **`PurchaseOrderService`** / `PurchaseOrderRepository` —
  - `create_draft(store_id, supplier_id, lines)` — computes `subtotal`,
    `total_cost` server-side from current `product_suppliers.cost_price`
    unless overridden per line; never trusts a client-supplied total (same
    rule as orders: "Client-submitted totals are ignored entirely").
  - `send(po_id)` — DRAFT -> SENT, sets `sent_at`. Only a DRAFT can be
    edited; SENT and later are immutable except for receiving/payment.
  - `receive(po_id, lines: [{item_id, quantity_received_now}])` — the
    critical transaction: validates PO is SENT/PARTIALLY_RECEIVED, updates
    `purchase_order_items.quantity_received`, inserts one `stock_movements`
    row per line with `reason=PURCHASE_RECEIVED`, atomically increments
    `products.stock_quantity`, recomputes PO status
    (all items fully received -> `RECEIVED` + `received_at`; some ->
    `PARTIALLY_RECEIVED`), writes `PURCHASE_ORDER_RECEIVED` audit log. All
    in one transaction — a failure anywhere rolls back the whole receipt,
    same discipline as `OrderService.create_order()`.
  - `record_payment(po_id, amount, method, notes)` — inserts a
    `purchase_order_payments` row, atomically re-sums `amount_paid` in the
    same transaction (`CHECK amount_paid <= total_cost` rejects
    overpayment), recomputes `payment_status`, writes
    `PURCHASE_ORDER_PAYMENT_RECORDED` audit log.
  - `cancel(po_id)` — only DRAFT/SENT (nothing received yet) can be
    cancelled outright; a PARTIALLY_RECEIVED PO must be received or have its
    remaining lines explicitly zeroed out first — no silent stock
    inconsistency.
- **`InventoryService`** — the only writer of `products.stock_quantity`
  outside of `PurchaseOrderService.receive()`:
  - `decrement_for_order(store_id, lines)` — called from inside
    `OrderService.create_order()`'s existing transaction (same place the
    discount atomic-increment already happens), atomic per-line
    `UPDATE products SET stock_quantity = stock_quantity - :qty WHERE id =
    :id AND (NOT track_inventory OR stock_quantity >= :qty)`. Zero
    `rowcount` on a tracked product -> order fails with a
    `PRODUCT_OUT_OF_STOCK` error, same shape as the existing
    `DISCOUNT_EXHAUSTED` failure path.
  - `restock_for_cancellation(store_id, lines)` — called when an order
    transitions to `CANCELLED` after having decremented stock; writes
    `RETURN_RESTOCK` movements.
  - `manual_adjustment(store_id, product_id, new_quantity, reason_note)` —
    store owner correction (stock take, damage, etc.), permission-gated
    same tier as `product:write`.

### Order flow change

`OrderService.create_order()` gains one step in its existing single
transaction (`ARCHITECTURE.md` §10): after pricing, before inserting
`order_items`, call `InventoryService.decrement_for_order()`. This is
additive to the existing sequence, not a rewrite — validate customer ->
validate store active -> lock/validate products -> compute pricing ->
**decrement stock** -> atomically consume discount usage -> insert order ->
insert order_items -> audit log -> commit.

On order cancellation, `OrderService` calls `restock_for_cancellation()` —
symmetric to how discount usage is *not* currently reversed on cancellation
today (open question, see §7).

---

## 5. Why a ledger instead of just mutable columns

Both `stock_quantity` on products and `amount_paid` on purchase_orders
*could* be plain mutable columns updated in place (that's what the discount
`current_uses` counter does). Two reasons to add the ledger tables
(`stock_movements`, `purchase_order_payments`) on top, not instead:

1. **The request explicitly asks for Odoo-grade reporting.** Odoo's
   inventory and accounting modules are ledger-based specifically because
   "what is the balance" and "how did we get here" are both real, frequently
   asked questions in a real business. A bare counter can only answer the
   first.
2. **Auditability matches this codebase's existing standard.** Every
   mutation elsewhere writes an `audit_logs` row already; the ledger tables
   are the domain-specific version of that same principle for money and
   stock specifically, queryable without parsing `audit_logs.details` JSON.

The mutable columns (`stock_quantity`, `amount_paid`) remain as
**denormalized current-state caches**, kept consistent with their ledgers
inside the same transaction — so every existing tenant-scoped read (product
lookup, PO lookup) stays a simple column read, not a `SUM()` over a ledger
on every request. Reports that need history query the ledger; everything
else reads the cached column.

---

## 6. Open decision — product/supplier relationship

Two viable models; recommend the first for this pass:

**A. Many-to-many via `product_suppliers`** (as designed above in §3.2). A
product can list several suppliers with different costs; a PO's line items
independently reference `product_id` + snapshot their own `unit_cost`, so
the PO doesn't strictly need `product_suppliers` to exist for a given
product — it's used for "who do we normally buy this from" and reorder
suggestions, not as a hard requirement.

**B. One supplier per product** — `products.supplier_id` +
`products.cost_price` directly, no link table. Simpler, fewer joins, matches
how a small single-location store usually actually operates. Loses the
ability to compare suppliers or record that the same product is sometimes
bought from a backup supplier.

Given the explicit ask for "professional, like Odoo" reporting (which
includes supplier comparison/spend-by-supplier reports), **A is
recommended** — Odoo itself models this as many-to-many
(`product.supplierinfo`). But it is more schema and more service-layer
complexity, so flagging for your explicit call before building.

---

## 7. Open questions — RESOLVED

1. **§6 product/supplier relationship** — **RESOLVED: many-to-many**, via
   `product_suppliers` as designed in §3.2.
2. **Stock enforcement strictness** — **RESOLVED: hard block at zero.** The
   atomic-decrement design in §4 (`InventoryService.decrement_for_order`)
   stands as specified; `track_inventory=False` remains the per-product
   opt-out for made-to-order items.
3. **Order cancellation restock** — **RESOLVED: yes, always restocks.**
   `OrderService` calls `InventoryService.restock_for_cancellation()` on any
   transition into `CANCELLED` (and `FAILED`, for symmetry — a failed order
   never legitimately held stock) after stock had been decremented. This is
   now a deliberate deviation from the discount-usage-not-reversed
   precedent, not an oversight — recorded here so a future reader doesn't
   flag the inconsistency as a bug.
4. **PO number format** — proceeding with `PO-000042`, store-sequential,
   computed as `MAX(existing) + 1` inside the creating transaction with
   retry-on-`IntegrityError` against a `UNIQUE(store_id, po_number)`
   constraint — same race-handling shape as order idempotency in
   `ARCHITECTURE.md` §10.
5. **Permissions — RESOLVED: store owner only**, for all three of create,
   alter (send/cancel), and delete(deactivate)/receive on a purchase order.
   This is a deliberate departure from the `product:write`/`discount:write`
   tier (`OWNER` + `MANAGER`): purchasing carries real money commitments
   (`total_cost`, `amount_paid`) that product/discount edits don't, so it
   gets its own tighter permission, `purchase_order:manage`, granted to
   `OWNER` only (and `PLATFORM_ADMIN`, matching every other `:manage`
   permission in the table). `STORE_MANAGER` and `STORE_EMPLOYEE` get
   `purchase_order:read` (they can see open POs and stock levels) but no
   write path at all — including receiving a delivery. If that turns out to
   be too strict in practice (e.g. an employee physically receiving a
   delivery has to find the owner to click "receive"), it's a one-line
   permissions-table change later, not a schema change.
   Suppliers themselves (the `suppliers` table, no money fields) stay at the
   existing `store:manage` tier (`OWNER` + `PLATFORM_ADMIN` — `store:manage`
   already excludes `MANAGER` in the current table), since a supplier
   record alone commits no money.
6. **Reporting endpoints** — proceeding with the three response shapes as
   proposed (`InventoryDashboardResponse`, `SupplierSpendResponse`,
   `StockMovementHistoryResponse`), **plus the AI-tool-parity requirement**
   — see §8.

---

## 8. Reporting must be AI-callable, not just button-callable

Your requirement: a store owner can either click a report button *or* just
ask the AI in chat ("how many units of X have we sold?") and get the same
answer, because both paths call the same underlying tool/service — the
button is not a separate implementation from the AI path, they converge on
one function.

**This surfaced a real architectural gap while designing it: there is
currently no AI chat surface for store owners at all.** Today's chat system
(`ChatSession`, `ChatService`, `SalesAgent`) is built exclusively for
customers:

- `chat_sessions.customer_id` is `NOT NULL` with a hard FK to `customers`.
- Every method on `ChatService` calls `auth.require_customer_id()` — there
  is no `store_id`-based path anywhere in that service.
- This is not an oversight; it is the identity-separation boundary
  `ARCHITECTURE.md` §4 describes as "a security boundary, not a
  convenience" — a `store_user` token is deliberately rejected by anything
  built around `require_customer_id()`.

Given that boundary is explicitly load-bearing, the right move is a
**parallel, symmetric owner-chat surface**, not loosening the customer one.
This mirrors how the codebase already handles the customer/store_user split
everywhere else (two login endpoints, two token families, two identical-
shaped but separate flows) rather than one shared path with an `if`
branching on context — consistent with the existing pattern, so a future
reader isn't surprised by it. This is a schema and service decision
implied by your instruction, not a new business trade-off, so it's recorded
here rather than asked as a question:

- **`owner_chat_sessions`** — same shape as `chat_sessions` (`started_at`,
  `last_activity_at`, `expires_at`, `status`, `ai_message_count`) but
  `store_user_id` + `store_id` instead of `customer_id`. Same expiry
  discipline (`ARCHITECTURE.md` §11) reused verbatim.
- **`owner_chat_messages`** — same shape as `chat_messages`.
- **`OwnerChatService`** — near-identical to `ChatService`, built around
  `auth.require_store_context()` (store_id + store_user_id) instead of
  `require_customer_id()`. Code duplication between the two services is
  intentional here, not an oversight to refactor away — collapsing them
  into one parametrized service would reintroduce exactly the kind of
  context-mixing `ARCHITECTURE.md` §4 forbids.
- **`OwnerAgent`** — thin reuse of the existing `SalesAgent` class (it is
  already generic over `LLMProvider` + `ToolRegistry` + `ToolContext`, see
  `app/ai/sales_agent.py` — no customer-specific logic lives in the agent
  loop itself, only in the tools and the system prompt). New system prompt
  (`OWNER_AGENT_SYSTEM_PROMPT`) scoped to "you help a store owner understand
  their own store's data — you never take actions that spend money or
  affect customers directly."
- **New `ToolContext`-equivalent for the owner path** carries the
  `store_user`-flavoured `AuthContext` and the owner's `store_id` directly
  (no `selected_store_id()` lookup needed — an owner's store is fixed by
  their token, not chosen mid-conversation the way a shopping customer
  picks a store).

### Report tools (the actual "AI trick" you asked for)

Each is a thin `Tool` subclass whose `run()` calls **the exact same service
method the button-triggered REST endpoint calls** — so the AI answer and
the dashboard number can never drift apart, and the AI never computes a
number itself, matching the existing rule that "the AI layer may summarise
this data in words but must never invent or recompute it"
(`app/schemas/report.py` docstring, already the codebase's stated principle
— this pass extends it to inventory/supplier data, doesn't invent it):

- `get_sales_summary(start, end)` -> calls `ReportService.sales_dashboard()`.
- `get_product_units_sold(product_name_or_id, start, end)` -> calls a new
  `ReportService.units_sold_for_product()`, matching your literal example.
- `get_inventory_status(product_name_or_id | None)` -> calls
  `InventoryReportService.dashboard()` (§3.7 stock fields + low-stock flag).
- `get_supplier_spend(supplier_name_or_id | None, start, end)` -> calls
  `SupplierReportService.spend_summary()`.
- `get_stock_movement_history(product_name_or_id, start, end)` -> calls the
  `stock_movements` ledger query.

Every tool argument schema takes a **name-or-id** for product/supplier
(free text like "the blue mug" resolved via existing product search, same
retrieval path `ProductRetriever` already provides per `ARCHITECTURE.md`
§13) since a store owner speaking naturally will say a product's name, not
paste a UUID — the button/dashboard path keeps using IDs directly, since a
UI click always has the ID already.

### Endpoints

- `POST /api/v1/owner-chat/sessions`, `POST .../messages`,
  `GET .../messages` — mirrors `chat_routes.py` shape exactly, `store_user`
  auth instead of customer.
- Existing REST report endpoints (`/reports/sales`, plus new
  `/reports/inventory`, `/reports/suppliers`, `/reports/stock-movements`)
  remain as-is for the button path — both paths converge on the same
  `ReportService`/`InventoryReportService`/`SupplierReportService` methods,
  per your requirement that the tool "shall be ready to be triggered by
  both a button or an LLM call."

## 9. Reports as downloadable pages, not files generated now

Per your instruction: every new report is a real page the owner opens (not
a chat-bubble wall of text) — sales, inventory, and supplier reports each
get their own dashboard screen in the Flutter store app, following the
existing `store_reports_screen.dart` pattern. **No new download/export
mechanism is being built in this pass.** The one that exists today —
`GET /reports/export/orders.csv`, `?access_token=` query-param auth for
plain browser navigation, `Content-Disposition: attachment` — is extended
with two more routes reusing the identical pattern:

- `GET /reports/export/inventory.csv`
- `GET /reports/export/purchase-orders.csv`

No PDF, no new export infrastructure, no background job — same
synchronous-CSV-response shape as the existing route, just pointed at the
new data.

## 10. Migration & testing plan (once approved)

- One Alembic migration: new enums, 8 new tables (6 supplier/inventory +
  `owner_chat_sessions` + `owner_chat_messages`), 4 new columns on
  `products`, matching how `99dedc537d78_initial_schema.py` and the two
  follow-up migrations are structured.
- Test layers per the existing `tests/{unit,integration,api,security}`
  split:
  - **unit**: PO total/remaining-amount math, stock decrement clamping,
    payment-status derivation.
  - **integration**: real-Postgres atomic stock decrement race (two
    concurrent orders over last unit of stock), atomic payment race, PO
    receive partial-then-full transition, order-cancellation restock.
  - **api**: full CRUD + receive + payment envelope/status codes; owner-chat
    session/message round trip.
  - **security**: cross-store supplier/PO/owner-chat access rejected (404,
    same enumeration-oracle reasoning as existing tenant-scoped resources),
    `STORE_MANAGER`/`STORE_EMPLOYEE` blocked from `purchase_order:manage`,
    a customer token rejected on every owner-chat route and vice versa
    (mirrors the existing identity-separation tests in
    `tests/security/test_permission_dependencies.py`).
  - **integration (AI)**: report tool call against `MockLLMProvider`
    returns the same figure the equivalent REST report endpoint returns for
    identical inputs — the convergence guarantee from §8 is a test, not
    just a design intent.

## 11. Build order

Sequenced so every step lands on a green test suite, and money/stock logic
(the highest-risk part) is proven before the AI and UI layers are added on
top:

1. Enums + permissions + `suppliers` + `product_suppliers` (schema, repo,
   service, routes, tests).
2. `products` stock columns + `stock_movements` +
   `InventoryService.decrement_for_order` / `restock_for_cancellation`,
   wired into the existing `OrderService.create_order()` transaction.
3. `purchase_orders` + `purchase_order_items` + `purchase_order_payments` +
   `PurchaseOrderService` (create/send/receive/pay/cancel).
4. `InventoryReportService` + `SupplierReportService` + REST endpoints +
   CSV export routes + Flutter report screens (button path complete and
   testable end-to-end before AI is added).
5. `owner_chat_sessions`/`owner_chat_messages` + `OwnerChatService` +
   `OwnerAgent` + report tools + owner-chat routes (AI path, converging on
   the same services step 4 already built and tested).
6. Flutter: owner chat screen (reuses the existing customer
   `chat_screen.dart` UI shell where feasible, new API client for the
   owner-chat endpoints).

I'll implement in this order and report back after each numbered step, so
you can redirect early if something looks off rather than after the whole
module is built.
