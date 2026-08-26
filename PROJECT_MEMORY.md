# Mr.Sales — Project Memory

Last updated: 2026-08-26 (V1 wrapped for the day — see morning-report note below)

## Owner instruction: tomorrow's first reply (2026-08-26)

The owner (Dr. Adham) said this session is done for the day and he'll ask
for a "morning report" next time. **The very first reply in the next
session, when he asks for the morning report, must be exactly:**

"V1 Completed" — followed by a best-shot proposal for V2.

Read `## Current State`, `## Recently Completed`, and the "Not yet done"
items in `## Next Steps` below to build that V2 proposal — the obvious
candidates already flagged in this file are: change-password endpoint,
Help & Support's implied third support-persona AI assistant (own RAG/MCP),
and the ARCHITECTURE.md §15 deferrals (real WhatsApp/voice providers,
payment capture, semantic search). Weigh these against whatever the owner
says he wants for V2 when he opens the conversation — don't just recite
this list verbatim if he's given new direction by then.

He also asked, at the end of this session, to close out the working
session and confirm memory was saved with a single word. That word was
already sent as this session's final reply — this file is the artifact
proving it was actually done, not just claimed.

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

- **Shipped and live-verified the full V1.0.0.1 UI/UX pass** (2026-08-26,
  commit `b9bcded`): Orders detail screen, Account/profile screen, Dark
  mode (with a real bug fix), Notifications toggle, and chat product cards
  with working discounts/add-to-cart. Change password and Help & Support
  deliberately excluded (owner decision) — both imply new backend surfaces
  (a password endpoint that doesn't exist; a third support-persona AI
  assistant with its own RAG), not UI wiring.
  - **Orders**: new `OrderDetailScreen` — quantity/product/total per line,
    single back button, cancel only while PENDING/CONFIRMED (same
    `cancelOwn` call the list used to have). List cards are now tappable
    instead of carrying their own cancel button.
  - **Account**: new `AccountScreen` + `CustomerApi` wrapping the
    already-built `GET`/`PATCH /customers/me`. Verified an edit
    (`last_name` -> "Customer One") actually persisted by checking the DB
    directly, not just the UI.
  - **Dark mode**: found and fixed a real bug — `ThemeNotifier.loadFromPrefs()`
    mapped a persisted `'dark'` string to `ThemeMode.light` (copy-paste
    error in `theme.dart`), so dark mode never survived an app restart even
    though the switching mechanism itself was already fully wired into
    `MaterialApp`. Wired the previously-dead "Appearance" settings tile to
    a Light/Dark/System picker. Verified live: switched to dark (whole app
    flipped instantly), did a full page reload, and the intro screen loaded
    dark — confirming the persisted preference now survives a restart.
  - **Notifications**: new local-only `NotificationPrefs` (on/off,
    `SharedPreferences`-backed like `ThemeNotifier`) — no delivery
    mechanism exists yet, matching the spec's own note that real push
    notifications are a V2 item.
  - **Chat product cards** (the one item needing real backend work):
    `SalesAgent.respond()` now returns an `AgentReply` carrying the last
    `search_products` tool result instead of discarding it;
    `AIGateway._build_product_cards` enriches up to 4 with a best-discount
    preview via a new `PricingService.preview_best_discount` (reuses the
    existing deterministic discount-selection logic for *display only* —
    checkout still goes exclusively through `quote_cart`, untouched);
    `AskAgentResponse` gained an optional `products` field. Client renders
    up to 4 boxes (image slot reserved, no real photos per spec) under the
    agent's reply, each with its own Add-to-cart button; "Show discounts"
    toggles revealing the precomputed discounted price rather than
    sending a second chat message (a real design decision made with the
    owner, not assumed). Verified live: a real chat turn ("Do you have any
    clothes?") produced two real product cards (Cotton T-Shirt 320 EGP,
    Hooded Sweatshirt 750 EGP) from the live database; tapping "Add to
    cart" added the item and the cart badge incremented to 1.
  - Backend: 362 existing tests still pass, plus one new assertion in
    `test_sales_agent_and_gateway.py` and one strengthened assertion in
    `test_chat_ask_route.py` (asserts `products` actually round-trips over
    real HTTP with a real DB row) — both pass.
  - One real transient issue hit during live testing, not a bug: a Gemini
    API `ReadTimeout` on the first chat attempt (confirmed via
    `docker logs mrsales-api-1` — genuine network timeout, not application
    code). A retry succeeded normally.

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
5. **V1.0.0.1 UI/UX pass (Orders detail, Account, Dark mode, Notifications,
   chat product cards) is done, committed (`b9bcded`), and live-verified**
   (2026-08-26) — see Recently Completed for the full breakdown. Change
   password and Help & Support explicitly deferred (owner decision) since
   both need new backend surfaces.
6. Not yet done: real change-password endpoint (no schema/route exists on
   either auth surface) and Help & Support's implied third
   support-persona AI assistant (own RAG/MCP) — both flagged, neither
   started, waiting on the owner to prioritize.
7. After the current push, re-check ARCHITECTURE.md §15 deferrals
   (WhatsApp/voice/payments/semantic search) for post-launch priority —
   still explicitly out of scope for the 48h window.

## Open Questions / Waiting on Owner

- None recorded as blocking right now — `SUPPLIER_INVENTORY_ARCHITECTURE.md`
  §8 notes one design fork was found and resolved without needing owner
  input, per standing instruction to only interrupt for real business
  decisions. Worth double-checking that resolution reads right once
  reviewed.

## V1.0.0.1 UI/UX pass (2026-08-26) — shipped, live-verified (commit `b9bcded`)

`V1.0.0.1.txt` was overwritten by the owner with a new spec (customer-side
UI/UX polish), superseding the old supplier-tables request the file
originally held. Full codebase survey done before planning (per the
spec's own instruction to prompt-engineer plan -> understand -> test ->
report -> deploy). Ground truth per item:

1. **Orders detail screen** — pure UI wiring, no backend change.
   `OrderApi.getOwn()` + existing `Order`/`OrderItem` fields already carry
   everything needed. Reference pattern: `PurchaseOrderDetailScreen` in
   `store_purchase_orders_screen.dart`. Cancel button reuses the same
   `cancelOwn()` call already wired in `orders_screen.dart`.
2. **Dark mode / Appearance toggle** — app-wide `ThemeNotifier` already
   exists and is wired into `MaterialApp` (`theme.dart`, `main.dart`), but
   nothing calls it yet (Appearance tile is a dead placeholder) AND there's
   a real bug: `loadFromPrefs()` maps `'dark'` -> `ThemeMode.light` (copy-paste
   error, `theme.dart` ~line 155) so a persisted dark preference loads as
   light on restart. Plan: fix the bug, wire the settings tile to
   `toggleTheme()`. `voice_conversation_screen.dart` is deliberately
   always-dark by design (immersive voice UI) and is NOT part of the
   app-wide theme system — leave it as-is.
3. **Notifications toggle** — pure UI wiring. Nothing exists beyond a dead
   label. Plan: local preference only (SharedPreferences, same pattern as
   ThemeNotifier), matching the spec's own note that real push
   notifications are a V2 item. No backend change.
4. **Account/profile screen** — backend already fully built
   (`GET`/`PATCH /customers/me` in `app/api/v1/customer_routes.py`), but no
   Dart `CustomerApi` wrapper exists yet and no screen exists. Plan: add a
   thin new `CustomerApi` client class + a new screen — no backend change
   needed for view/edit. **Change password is explicitly OUT of scope for
   this pass** (owner decision, 2026-08-26) — no endpoint exists on either
   auth surface (`app/api/v1/auth_routes.py` has no change-password route,
   `app/schemas/auth.py` has no matching schema); would need real new
   backend work, deferred.
5. **Help & Support** — explicitly OUT of scope for this pass (owner
   decision, 2026-08-26). The spec's ask implies a THIRD AI assistant
   (support-persona, its own RAG/MCP setup) distinct from the existing
   customer sales agent and owner reporting agent — real new backend work,
   not UI wiring, so flagged and deferred rather than built silently.
6. **Chat product cards + working Show discounts/Add to cart** — the one
   item needing real backend work. Today `/chat/sessions/{id}/ask` returns
   a bare `{reply: string}` (`app/schemas/chat.py` `AskAgentResponse`); the
   AI's tool-calling loop DOES produce structured product data internally
   (`SearchProductsTool`/`GetProductDetailsTool` in
   `app/ai/tools/product_tools.py`) but it's discarded before reaching the
   client — `AIGateway.handle_customer_message` only returns the final
   text. Products DO have a real image relationship in the data model
   (`ProductImage` in `app/models/product.py`), it's just not selected by
   the product tools yet — a small addition, not a new feature area. Plan:
   add an optional `products` field to `AskAgentResponse`, surface the last
   tool call's product results through the gateway, parse them client-side,
   render up to 4 as cards (per spec: "top 4 recommendations... with their
   original price"), wire `_QuickChip`'s Show discounts/Add to cart to real
   actions (`_QuickChip` currently has no `onTap` at all — not even dead,
   literally not tappable). Cart wiring reuses the existing `CartState`
   already used by `product_details.dart`/`cart_screen.dart`.

**Approved order of work**: (1) Orders detail, (2) Dark mode fix+wiring,
(3) Notifications toggle, (4) Account/profile screen, (5) Chat product
cards (the one needing the backend reply-shape change). Change password
and Help & Support excluded from this pass per owner decision. Test each
step live before moving to the next, staying within the 10-25 total live
API request budget set in `V1.0.0.1.txt` — prefer DB-level verification
over repeated UI round-trips, as established earlier this session.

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

## Standing Instructions (2026-08-26) — API request budget

`V1.0.0.1.txt` was overwritten by the owner (uncommitted local edit,
2026-08-26) with a new UI/UX task list superseding the old supplier-tables
request it originally held. That task list sets an explicit hard budget:
**only 10-25 live API requests total for this pass** (chat/AI calls
especially, since those cost money) — ask for permission before exceeding
it. This is tighter than the earlier "don't hammer the API" guidance and
should be treated as the current operative limit. Plan test/verification
steps economically: prefer checking the database directly (already an
established pattern this session) over repeated UI round-trips through
the live AI chat, and batch what manual clicking is needed rather than
re-testing the same flow multiple times.
