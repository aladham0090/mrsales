# V1.0.0.5 — "wire it all up together" (owner-reported after review)

## What the owner saw

Placed two POS orders as `v104-paid@mrsales.demo` (one with the shift timer
on, one off). Neither appeared in inventory / orders / reports.

## Root cause — NOT a data bug

Checked the dev DB directly. Both orders were **fully wired end to end**:
- `pos_orders` rows (#3 with `shift_id`, #4 without) — both COMPLETED, CASH.
- `pos_order_items` with price snapshots.
- `stock_movements` `ORDER_SOLD` — stock decremented (Bluetooth Speaker
  40→33 across all sales, USB-C Cable 40→39).
- `store_cash_movements` `IN / POS_SALE` for 1750.00 and 1870.00 — cash pool
  credited.
- The closed shift's snapshot: 1 order, 1 completed, net 1750.00.

The database is correct. The gap was **UI**: POS sales are a separate table
(`pos_orders`) and nothing in the store app surfaced them.
- The "Orders" screen lists customer `orders` (different table) — by design.
- The store reports/dashboard aggregated only `orders`, never `pos_orders`
  or the cash ledger.
- No screen listed POS sales or past shifts at all.
- The POS screen's own product grid was cached, so stock looked unchanged
  right after a sale.

## What was added

### Backend
- `app/schemas/report.py`: new `PosSalesSummary` block on
  `SalesDashboardResponse` (`order_count`, `revenue`, `voided_count`,
  `voided_total`, `cash_pool_balance`, `currency`) — a **separate** block so
  the existing online-order numbers are untouched.
- `app/repositories/pos_order_repository.py`: `window_summary(store_id,
  start, end)` — COMPLETED count+revenue and VOIDED count+total for POS
  orders created in the window (`end` exclusive, matching the online
  reports).
- `app/services/report_service.py`: `sales_dashboard` now also fills `pos`
  from `window_summary` + `StoreCashMovementRepository.pool_balance`.

### Flutter — new screens, all consuming existing endpoints
- `store_pos_history_screen.dart` — "POS sales" drawer tile. Lists
  `pos_orders` (receipt #, items, total, method, status), a cash-pool /
  today header, status filter chips, and a Void action on completed sales.
- `store_shifts_screen.dart` — "Shifts" drawer tile. Lists open + closed
  shifts; tap for the full report (owner, counts, gross/net, the shift's
  orders). Needs `report:read` to list.
- `store_reports_screen.dart` — new "In-store sales (POS)" section: POS
  revenue, POS order count, all-time cash pool, voided count/total for the
  range.
- `report_api.dart` — `PosSalesSummary` model + `SalesDashboard.pos`.
- `store_pos_screen.dart` — after a sale completes, the product grid
  re-pulls (`_productsFuture` reset) so on-screen stock matches the server;
  cart + keypad selection cleared too.
- `store_drawer.dart` — "POS sales" and "Shifts" tiles added next to
  "Create order" and "Deliveries" (all under the `posOrders` entitlement).

Inventory / Products screens already re-fetch on open (fresh route push) and
have pull-to-refresh, so they show decremented stock once reopened — the
only stale surface was the POS grid, now fixed.

## Tests

- `tests/integration/test_subscription_and_report_services.py`:
  `test_sales_dashboard_includes_pos_sales_separately` (new) — a cash POS
  sale shows in `dashboard.pos`, never in `dashboard.summary`; a void
  reverses it; cash pool math checked. `test_sales_dashboard_currency_
  falls_back_when_no_orders` extended to assert the zeroed POS block.
- Suites run green after the change: `test_subscription_and_report_services`
  (14), `test_chat_subscription_report_routes`, `test_owner_chat_and_report_
  tools`, plus all POS/shift/dispatch suites — **76 passed** in one batch.
- `flutter analyze` on all 8 changed files: "No issues found".
- Live API confirmed serving `PosSalesSummary` / `SalesDashboard.pos` after
  uvicorn `--reload`. Flutter dev server restarted (it does not hot-reload).

## Still not wired (unchanged from before)

- Per-store agent persona — belongs with the voice/agents/prompts phase.
- Dedicated delivery-agent login/home in the app.
- Nothing committed — owner reviews first.
