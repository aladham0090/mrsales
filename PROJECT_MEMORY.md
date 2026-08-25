# Mr.Sales — Project Memory

Last updated: 2026-08-25 (mid-day push toward 48h launch)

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
inventory/supplier reporting). Backend Steps 1-6 done. Step 7 (Flutter
supplier + purchase-order wiring) completed and committed 2026-08-25
(commits `6e59a23`, `4841710`) — see Recently Completed. Now working
through the remaining backend items for the 48-hour launch deadline (see
Standing Instructions below); scoping that work now.

**Confirmed scope for the 48h push (owner decision, 2026-08-25)**: backend
is fully built for Supplier & Inventory — all routes exist and the engine
is live. WhatsApp/voice/payments/semantic search confirmed out of scope (no
credentials in `.env`).

Closed during this pass: `StoreProductApi.importProducts()` had no UI
caller. Fixed by adding an Import button to `store_products_screen.dart`
(commit `0106f02`), reusing `import_result_sheet.dart`'s
`pickImportFile`/`showImportFailureSheet` already built for PO import.

A scripted cross-check (every `Future<...>` method on `lib/api/*.dart`
classes vs. every call site in `lib/`) found 5 other unused API methods,
all pre-existing from earlier build steps, not part of this pass:
`AuthApi.me`, `ChatApi.endSession`, `ChatApi.selectStore`,
`OrderApi.cancelOwn`, `OwnerChatApi.endSession`, `ProductApi.getPublic`.
Left untouched — out of scope for the supplier/PO wiring task — but worth
asking the owner about before launch, since an unreachable "end session" or
"cancel my order" action could be a real product gap, not just dead code.

## Recently Completed

- Step 7: wire suppliers + purchase orders into store drawer navigation,
  fix a nullable `context.headlineSmall?.copyWith` bug found by
  `flutter analyze` (commits `6e59a23`, `4841710`)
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

1. Supplier/PO/import Flutter wiring is done and committed (`6e59a23`,
   `0106f02`). `flutter analyze` clean; backend routes confirmed to match.
2. Backend test suite (362 tests) has NOT been re-run end-to-end since
   these changes — it needs Docker Postgres, which is now up (confirmed
   2026-08-25), but per owner instruction testing is deferred to later
   today, done together with the owner, not continuously during the build.
3. Ask the owner about the 5 orphaned API methods noted above before
   launch — may be real gaps, not dead code.
4. After the current push, re-check ARCHITECTURE.md §15 deferrals
   (WhatsApp/voice/payments/semantic search) for post-launch priority —
   still explicitly out of scope for the 48h window.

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
