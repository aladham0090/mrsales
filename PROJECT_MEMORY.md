# Mr.Sales — Project Memory

Last updated: 2026-08-25 (evening — supplier/PO screens live-tested)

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

**All 5 previously-orphaned API methods investigated and resolved
(2026-08-25):**

- `OrderApi.cancelOwn` — **real gap, fixed.** Backend allows a customer to
  cancel their own order while `PENDING`/`CONFIRMED`
  (`_CUSTOMER_CANCELLABLE` in `order_service.py`), auto-restocks on cancel,
  but `orders_screen.dart` had no cancel button at all. Added
  `Order.isCancellableByCustomer` + a confirm-dialog "Cancel order" button
  that only shows on cancellable orders.
- `ChatApi.endSession` / `OwnerChatApi.endSession` — **real gap, fixed.**
  Ending a chat session is terminal server-side (status -> `COMPLETED`,
  cannot resume), so it must never fire automatically on `dispose()` — it
  needs a deliberate user action. Added a "new conversation" icon button to
  both `chat_screen.dart` (customer) and `store_assistant_screen.dart`
  (owner) that ends the current session, then starts a fresh one.
- `ChatApi.selectStore` — **not a gap, correctly unused from the UI.** This
  route is driven by an AI tool (`app/ai/tools/session_tools.py`'s
  `select_store` tool) that the sales agent calls mid-conversation when a
  customer says which shop they want ("I want to shop at Joe's Grocery").
  It was never meant to be a direct Flutter API call. Left as-is.
- `AuthApi.me` — **not a gap, deliberate design.** `AuthState._restore()`
  intentionally restores session state from local storage rather than
  calling `/auth/me`, so a stale/expired token surfaces naturally on the
  first real request's 401 instead of an extra round-trip on every app
  launch. Documented in a comment already in `auth_state.dart`. Left as-is.
- `ProductApi.getPublic` — **not a gap, no caller need.** `ProductDetails`
  is only ever navigated to from `ProductCard`, which already holds the
  full `StoreProduct` object from a search result — there's no id-only
  deep-link entry point anywhere in the app yet. Left as-is; would become
  relevant if deep links are added later.

## Recently Completed

- **Live-tested supplier and purchase-order screens end-to-end, found and
  fixed a real stale-data bug** (2026-08-25): logged in as
  `demo-store-1@mrsales.demo` (store login is reachable via "Create An
  Account" -> "Register as a provider" -> store sign-in, not obvious from
  the main flow). Verified against the real DB: supplier list/edit form
  pre-fill, the supplier spend report's aggregates (`85000 EGP` total
  spend, per-supplier breakdown), a **partial PO receive** (30 of 60 units
  — produced a `PURCHASE_RECEIVED` stock_movements row, status ->
  `PARTIALLY_RECEIVED`, Cancel button correctly hidden once any stock
  arrived), and a **partial PO payment** (2000 of 6000 — produced a real
  `purchase_order_payments` row, status -> `PARTIALLY_PAID`).
  While testing, found that the purchase-order list never refreshed after
  returning from the detail screen via the back button — only the
  confirm-dialog-driven pop path reloaded it, so a cancelled/sent/received
  order kept showing its old status until a manual pull-to-refresh. **A
  first fix attempt (routing the change through `PopScope` +
  `Navigator.pop(context, _changed)`) passed `flutter analyze` clean but,
  when rebuilt and re-tested live, did NOT actually fix the bug** — three
  separate live retest attempts still showed stale data. Replaced with a
  simpler fix that was then verified working live: `_openDetail` in
  `store_purchase_orders_screen.dart` now unconditionally reloads the list
  on return, regardless of how the detail screen was left (commit
  `f622c13`). Lesson for next time: for this app, `flutter analyze` passing
  is necessary but not sufficient proof a UI fix works — a live rebuild +
  re-test caught a real regression the analyzer couldn't see.
  Also learned: Flutter web served via a plain static server does not
  reliably hard-reload on a same-tab `navigate`/query-string cache-bust
  even with no service worker registered — closing the tab and opening a
  fresh one was what reliably picked up a new build during this session.
- **Verified order cancellation and chat "new conversation" end-to-end
  against the real running app** (2026-08-25): built Flutter web
  (`flutter build web`), served it on `127.0.0.1:8765` (the port already
  allow-listed in `.env`'s `CORS_ALLOW_ORIGINS`), logged in as
  `demo-customer-1@mrsales.demo`. Confirmed via the DB directly, not just
  the UI: cancelling order `#b904e8a2` set its status to `CANCELLED` and
  produced two `RETURN_RESTOCK` stock_movements rows; clicking "new
  conversation" in chat moved the old `chat_sessions` row to `COMPLETED`
  and created a fresh `ACTIVE` one, matching the intended terminal
  semantics exactly. One real Gemini message was sent ("Hello") to get a
  non-empty session for the new-conversation test — kept to the minimum
  needed, per the standing instruction not to hammer the live API.
  Demo data was re-seeded afterward to reset to a clean state for the
  next person to test with. No project run-skill existed yet for this
  app; none was generated since the manual steps were quick, but if this
  becomes a recurring need, `/run-skill-generator` would capture it (the
  key details: `flutter build web`, serve `build/web` on port 8765
  specifically — not 3000 or a random port — via any static server, since
  that's the one CORS already allows).
- Investigated and resolved all 5 orphaned API methods: fixed customer
  order cancellation and chat "new conversation" (both real gaps), and
  confirmed the other 3 (`selectStore`, `me`, `getPublic`) are correctly
  unused, not bugs (see In Progress for detail)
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

1. Order cancellation and chat "new conversation" are done, committed
   (`0bbce54`), AND verified end-to-end against the real running app + DB
   (2026-08-25) — no longer just code-reviewed.
2. Supplier/PO/import Flutter wiring is done, committed (`6e59a23`,
   `0106f02`), AND now live-tested end-to-end (2026-08-25) — supplier
   CRUD, spend report, PO create/send/receive(partial)/pay(partial)/cancel
   all verified against the real DB. One real bug found this way (stale
   list on back-navigation) and fixed (`f622c13`). Not yet click-tested:
   the "New purchase order" creation form and the CSV/xlsx PO import
   sheet's upload flow itself (only their surrounding screens were
   exercised) — worth a pass if time allows before launch.
3. Backend test suite (362 tests) has NOT been re-run end-to-end since
   these changes — it needs Docker Postgres, which is now up (confirmed
   2026-08-25), but per owner instruction testing is deferred to later
   today, done together with the owner, not continuously during the build.
4. All 5 orphaned API methods resolved (2 real gaps fixed, 3 confirmed
   correctly unused) — see In Progress for the full breakdown.
5. After the current push, re-check ARCHITECTURE.md §15 deferrals
   (WhatsApp/voice/payments/semantic search) for post-launch priority —
   still explicitly out of scope for the 48h window.

## Open Questions / Waiting on Owner

- None recorded as blocking right now — `SUPPLIER_INVENTORY_ARCHITECTURE.md`
  §8 notes one design fork was found and resolved without needing owner
  input, per standing instruction to only interrupt for real business
  decisions. Worth double-checking that resolution reads right once
  reviewed.

## Outstanding: run-skill-generator not yet created

Owner asked for a `/run-skill-generator`-produced project skill so the app
launch process is repeatable and ready for live testing together. This is
a slash command reserved for direct user invocation — it cannot be called
by the assistant on the user's behalf, and the assistant was told not to
replicate its workflow manually either. **Owner needs to type
`/run-skill-generator` themselves** when ready; the assistant can supply
the key launch facts gathered this session (see the live-test log entries
above: `flutter build web`, serve `build/web` on port `8765` specifically
because that's what `.env`'s `CORS_ALLOW_ORIGINS` allows, docker-compose
for the backend, `scripts/seed_demo_data.py` for test data, and the store
login path via "Create An Account" -> "Register as a provider").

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
