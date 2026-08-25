# Mr.Sales — Project Memory

Last updated: 2026-08-25

## Current State

A multi-tenant selling platform for small shops: FastAPI/async Postgres
backend (layered route -> service -> repository, strict tenant scoping,
JWT-based dual identity for customers vs. store users) plus a Flutter mobile
app covering both the customer-facing chat/shop experience and the
store-owner dashboard. Core commerce (products, orders, discounts,
subscriptions, reporting) and both AI assistants (customer sales agent,
owner reporting agent) are built and working, backed by an abstract LLM
provider layer (mock provider for tests, OpenAI-compatible/Gemini for real
use). Backend test suite: 362 tests, all passing (as of the "How it works"
doc dated 2026-08-25). WhatsApp, voice, real payment capture, and semantic
search are intentionally stubbed (interfaces only, documented in
`ARCHITECTURE.md` §15).

## In Progress

**Supplier & Inventory module** (see `SUPPLIER_INVENTORY_ARCHITECTURE.md` —
architecture approved 2026-08-24, adds suppliers, real product stock,
purchase orders with a payment/receiving lifecycle, and Odoo-grade
inventory/supplier reporting). Build has progressed through backend Steps
1-6 plus a "How it works" doc pass (see commit log below). Currently staged
but **not yet committed**: Flutter wiring for suppliers, purchase orders,
and CSV/Excel bulk-import result UI —
`mobile_app/lib/api/supplier_api.dart`, `purchase_order_api.dart`,
`store/import_result_sheet.dart`, plus edits to `api_client.dart` and
`store_product_api.dart`. Untracked (not yet staged): the architecture doc
itself, `V1.0.0.1.txt` (the original owner request), and three mobile
screens — `store_purchase_orders_screen.dart`, `store_suppliers_screen.dart`,
`store_supplier_report_screen.dart`.

## Recently Completed

- Add "How it works.txt" owner reference document
- Add bulk product and purchase-order import from CSV/xlsx
- Add idempotent demo data seed script
- Fix docker-compose LLM override and add production env template
- Step 6: Flutter owner assistant screen and owner-chat API client
- Step 5: owner chat surface, OwnerAgent and read-only report tools
- Step 4: inventory and supplier reporting, CSV exports, Flutter report screens
- Step 3: purchase orders with receiving and payment ledger
- Step 2: product stock, stock_movements ledger, order decrement and restock
- Step 1: suppliers and product_suppliers, new enums and permission tiers

## Next Steps

1. Finish and commit the in-progress Flutter supplier/PO/import wiring
   (files listed above are staged/untracked, not committed).
2. Confirm the three untracked store screens (`store_purchase_orders_screen`,
   `store_suppliers_screen`, `store_supplier_report_screen`) are wired into
   app navigation/routing, not just sitting as standalone files.
3. Run the full backend test suite + `flutter analyze`/build to verify
   nothing broke before committing the batch.
4. Decide next priority after Supplier & Inventory lands: candidates are
   real WhatsApp/voice providers, payment capture, or semantic search —
   all currently stubbed per `ARCHITECTURE.md` §15.

## Open Questions / Waiting on Owner

- None recorded as blocking right now — `SUPPLIER_INVENTORY_ARCHITECTURE.md`
  §8 notes one design fork was found and resolved without needing owner
  input, per standing instruction to only interrupt for real business
  decisions. Worth double-checking that resolution reads right once
  reviewed.

## Standing Instructions (2026-08-25)

- **Hard deadline: app launches for testing in 48 hours (by ~2026-08-27
  evening).** Priority is finishing all remaining backend + wiring work
  first; end-to-end testing happens together with the owner later, not
  continuously during the build.
- Docker Desktop is running and the Mr.Sales engine (Postgres, etc.) is up
  and confirmed working by the owner as of this note.
- Do not send a lot of test requests to the live API while building — avoid
  hammering the running engine; light/necessary verification only.
- Real API keys/config already live in the `.env` file — wire new work to
  the real API, not mocks, using what's already configured there.
- When something is ambiguous, ask — the owner explicitly said "ask
  whenever you want" rather than guessing silently on business decisions.
