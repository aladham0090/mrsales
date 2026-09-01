# Mr.Sales V1.0.0.4 — Engineered Build Prompt (self-directed)

**Source of truth for scope:** `00_owner_request.txt` (the owner's raw list).
This document is the engineering translation. Where the two disagree, the
owner's intent wins and this file is corrected — never the other way.

**Standing rules carried from the project:**
- Version 2 (`D:/Adham/Mr.Sales/Version2/`) stays **paused**. No V2 work.
- Layering is non-negotiable: `route → service → repository → SQLAlchemy → PostgreSQL`.
  Routes are transport only (no money math, no model-attribute business logic);
  repositories take tenant scope as an explicit argument; the **service** owns
  the transaction boundary (`commit`), repositories only `flush`.
- RBAC is permission-based (`app/core/permissions.py`). New capability ⇒ new
  `Permission` enum member wired into the role frozensets, never a role-name check.
- All LLM/audio vendor access goes behind an interface in `app/ai/` or
  `app/integrations/`. Nothing else imports a concrete provider.
- Clean code: type hints throughout, docstrings state business purpose,
  `ruff`/`black`/`mypy` clean, no god-files (>~400 lines ⇒ split by
  sub-responsibility within the domain).
- Every schema change ships with an Alembic migration in the same change.
- Every feature ships with tests (unit in the domain, integration in
  top-level `tests/`) and a `PROJECT_MEMORY.md` update.
- Ask before guessing business logic. Open questions are tracked in
  `02_open_questions.md` and must be answered before the dependent phase starts.

---

## 0. The five-epoch thinking phase (do this before writing any code)

Run five explicit reasoning passes at medium→high effort. Each pass writes its
findings into `03_thinking_log.md` before the next begins. Do not collapse
them — the point is to catch the schema/loop/tenancy traps *before* they cost
a rewrite.

- **Epoch 1 — Ground truth.** Re-read the four feature areas against the real
  code. For each: what already exists, what is stubbed, what is missing
  entirely. Confirm every claim with a file:line. Output: a per-feature
  "exists / stub / missing" table.
- **Epoch 2 — Boundary & schema impact.** For each feature, list every table
  touched, every new table, every new enum value, every new `Permission`, and
  every migration. Flag the hard constraints: `orders.customer_id` NOT NULL,
  no store balance field, payment capture is a stub, no tier concept. Decide
  for each whether it is a schema change or can be modelled without one.
- **Epoch 3 — Business-logic forks.** Enumerate every point where the spec is
  ambiguous or a real business decision is required (money rounding, what
  "amount pool" means, refund/cancel of a POS cash order, whether campaigns
  actually call Meta or just persist, which STT/TTS provider, what "free tier"
  means and who it applies to). Write them into `02_open_questions.md`. Do
  **not** proceed on any fork until the owner answers.
- **Epoch 4 — Sequencing & risk.** Order the phases so nothing half-built
  blocks the next. Identify the riskiest step per feature and its rollback.
  Decide the test strategy per phase (what is unit, what needs Docker
  Postgres, what needs a live API call and how few).
- **Epoch 5 — Definition of done & review.** For each feature write the
  concrete acceptance checks (API + UI + DB-level verification). Re-read the
  plan once more for cross-domain leakage, missing audit-log entries, and
  missing tenancy scoping. Only then start Phase 1.

---

## 1. Feature A — Voice, working end to end

**Goal:** the customer voice screens actually listen, transcribe, run the
existing sales agent, and speak the reply back. Voice messages are persisted
with `MessageType.VOICE` and an `audio_reference`.

**Known state:**
- `mobile_app/lib/voice_entry_screen.dart`, `voice_conversation_screen.dart`
  are animation-only; mic/keyboard/speaker buttons are `onTap: () {}`.
- `app/integrations/speech_to_text/__init__.py` and `text_to_speech/__init__.py`
  are empty.
- Chat message model already has `message_type` + `audio_reference`.
- `.env` LLM key is Gemini via the OpenAI-compatible endpoint — **that
  endpoint does not do STT/TTS.** Provider choice is an open question
  (`02_open_questions.md` Q1).

**Backend plan (once Q1 is answered):**
1. `app/integrations/speech_to_text/base.py` — `SpeechToTextProvider` ABC:
   `async def transcribe(audio: bytes, *, mime_type: str, language: str | None) -> Transcript`.
2. `app/integrations/text_to_speech/base.py` — `TextToSpeechProvider` ABC:
   `async def synthesize(text: str, *, voice: str | None, language: str | None) -> Audio` (bytes + mime).
3. One concrete provider each, selected by new settings
   (`STT_PROVIDER`, `TTS_PROVIDER`, keys/URLs) in `app/core/config.py` and
   `.env.example`. A `mock`/`null` implementation for tests (deterministic,
   no network) — mirrors how `LLMProvider` already has a mock.
4. Audio storage: where does `audio_reference` point? Needs a decision
   (`02_open_questions.md` Q2) — local disk under a media dir, or just an
   in-DB/opaque id. Keep it behind a tiny `AudioStore` seam so it can change.
5. Route: extend the chat flow so a voice turn is
   `POST /chat/sessions/{id}/voice` (multipart audio in) →
   STT → `AIGateway.handle_customer_message` (unchanged) → TTS →
   response carries the reply text + a URL/id for the reply audio. Persist
   both the customer VOICE message and the agent VOICE message via
   `ChatService` (do not bypass it — session expiry/rate-limit rules live there).
6. Rate limiting: reuse the existing `AIRateLimiter`. STT/TTS calls count
   against a sensible budget; add per-minute caps in config.

**Flutter plan:**
1. Add packages (justify each in the PR): an audio recorder + player. Prefer
   `record` + `just_audio` (or `audioplayers`) — confirm they support web,
   since the app is tested as Flutter web. Add mic permission handling.
2. `voice_conversation_screen.dart`: wire the mic button to start/stop
   recording, POST to `/chat/sessions/{id}/voice`, show a real "listening /
   thinking / speaking" state machine, play the returned audio, show the
   transcript + reply text as chat bubbles. Keyboard button drops back to
   text chat with the same session.
3. `voice_entry_screen.dart`: the mic hero starts a session and pushes the
   conversation screen already recording.
4. Errors (no mic permission, STT failure, provider down) surface as
   in-screen messages, never silent.

**Tests:** provider unit tests against the mock; an integration test that
posts a fixture audio blob and asserts a VOICE customer message + VOICE agent
message land with `audio_reference` set; `flutter analyze` clean; one live
end-to-end voice round trip with the owner (budgeted, see Q1).

---

## 2. Feature B — Campaigns

**Goal:** a **Campaigns** entry in the store sidebar opening a form that
captures a campaign brief and persists it. Whether it also pushes to Meta /
TikTok / WhatsApp is an open question (`02_open_questions.md` Q3) — default
assumption for now: **persist only**, no outbound ad-platform calls, so no
secrets leave the box.

**New backend surface:**
- Model `app/models/campaign.py` — `campaigns` table, tenant-scoped by
  `store_id`. Fields:
  - `id`, `store_id` (FK, CASCADE), `name` (optional, default derived)
  - `daily_budget` `Numeric(12,2)` + `currency`
  - `target_audience` `Text` (free text; UI shows a placeholder)
  - `duration_days` `Integer` (CHECK > 0)
  - `status` enum `CampaignStatus` (DRAFT / SCHEDULED / RUNNING / ENDED / CANCELLED)
  - `starts_at` / `ends_at` (nullable until scheduled)
  - Channel handles: `facebook_page`, `instagram_page`, `tiktok_page`,
    `whatsapp_business_number` (all nullable `String`)
  - `meta_api_key` — **secret.** Do not store plaintext. Decision needed
    (`02_open_questions.md` Q4): encrypt at rest, or store a reference only.
    Never log it, never return it in a response body.
  - `product_ids` — the advertised products. Join table
    `campaign_products (campaign_id, product_id)` with a CHECK/'"products
    belong to the same store" guard in the service.
  - timestamps via the existing mixins.
- Enum `CampaignStatus` in `app/core/enums.py`.
- `Permission.CAMPAIGN_MANAGE` (owner + manager? — see Q5) wired into
  `app/core/permissions.py` role sets and `WRITE_PERMISSIONS`.
- New `AuditAction` values: `CAMPAIGN_CREATED`, `CAMPAIGN_UPDATED`,
  `CAMPAIGN_CANCELLED`.
- Schemas `app/schemas/campaign.py` — `CampaignCreateRequest` (validates
  product ids non-empty, budget > 0, duration > 0, audience present),
  `CampaignResponse` (**never** includes `meta_api_key`), list/paged.
- Repository `app/repositories/campaign_repository.py` — tenant-scoped CRUD +
  the product-link management.
- Service `app/services/campaign_service.py` — creates the campaign, verifies
  every `product_id` is an active product of the caller's store, writes the
  audit entry, owns the transaction.
- Routes `app/api/v1/campaign_routes.py`, prefix `/campaigns`, mounted in
  `app/api/v1/router.py`. `POST /campaigns`, `GET /campaigns`,
  `GET /campaigns/{id}`, `PATCH /campaigns/{id}` (status/edits),
  `POST /campaigns/{id}/cancel`.
- Alembic migration for the two new tables + enum.

**Flutter:**
- `mobile_app/lib/api/campaign_api.dart` — client for the above.
- `mobile_app/lib/store/store_campaigns_screen.dart` — the form:
  1. product multi-select (loads the store's own products via
     `StoreProductApi.list`)
  2. daily budget (numeric, currency shown)
  3. target audience (free text, **placeholder**: e.g. "Women 25–40 in Cairo
     interested in skincare")
  4. run duration in days (numeric)
  5. Meta business API key (obscured field)
  6. Facebook page name or URL
  7. Instagram page name or URL
  8. TikTok page name or URL
  9. WhatsApp business number
  A list of existing campaigns above/below the form.
- `store_drawer.dart`: add a **Campaigns** tile (icon e.g.
  `Icons.campaign_outlined`) in an appropriate section, navigating to the
  new screen. Respect the tier gate from Feature C.

**Tests:** service unit tests (product-ownership guard, budget/duration
validation, secret never echoed), integration test for create+list, a test
asserting `meta_api_key` is absent from every response body, `flutter
analyze` clean.

---

## 3. Feature C — Tier-gated sidebar visibility

**Goal:** free tier sees only **Products, Discounts, Locations,
Subscriptions**. All paid tiers see everything.

**Open questions first (`02_open_questions.md` Q6–Q8):**
- The spec says "customer of the free tier" but names the **store** sidebar.
  Confirm: is this the **store** account's subscription tier gating the
  **store drawer**? (Working assumption: yes.)
- There is **no tier concept today**. `subscription_plans` are generic priced
  rows keyed by `code`. Options:
  a. Add `tier` (`FREE` / `PAID`) to `subscription_plans`, seed a `free`
     plan, and treat "no active subscription" as free.
  b. Treat any store with no ACTIVE/TRIALING subscription as free, and any
     with one as paid (no schema change).
  Need the owner's call.
- Exact list of "the rest of the features" that become paid-only: everything
  in the drawer except the four named (Assistant, Inventory, Suppliers,
  Purchase orders, Staff & roles, Store profile, Campaigns, Create Orders).
  Confirm Store profile should really be paid-gated — it may need to stay
  visible.

**Backend plan:**
- A single source of truth for "is this store on a paid tier": add
  `SubscriptionService.get_effective_tier(auth) -> StoreTier` (enum `FREE` /
  `PAID`), implementing whichever of (a)/(b) the owner picks.
- Expose it: extend `GET /subscriptions/current` response (or add
  `GET /stores/me/entitlements`) with `tier` and a `features: [...]` allow-list
  so the client does not hard-code the mapping. Server is authoritative; the
  UI gate is cosmetic only — the actual endpoints for paid features must
  **also** enforce the tier (a free store calling a paid endpoint gets 402/403).
- New `Permission` is not the right tool (tier ≠ role); enforce with a small
  `require_tier(PAID)` dependency or a service-level check.

**Flutter plan:**
- On store login / dashboard load, fetch entitlements, hold in `AuthState`.
- `store_drawer.dart` renders each tile only if its feature key is in the
  allow-list (or shows it disabled with an "Upgrade" hint — owner's choice,
  Q8).

**Tests:** unit test for `get_effective_tier` across (no sub / trialing /
active / cancelled / expired); integration test that a free store gets
403/402 from a paid endpoint; `flutter analyze` clean.

---

## 4. Feature D — Create Orders (in-store POS)

**Goal:** a **Create Orders** entry in the store sidebar opening the
POS-style screen in `ref_create_order.png`. Building an order from the
store's own products, then **Go to payment** → choose **Cash / Card / Local
wallet (InstaPay, Vodafone Cash)**. Choosing **Cash** completes the order:
receipt generated, order amount added to the store's amount pool, sold items
deducted from inventory (so weekly checks and low-stock/reorder
notifications are accurate).

**Hard constraints found in code (all need Q-answers — Q9–Q13):**
- `orders.customer_id` is **NOT NULL**, `ondelete=RESTRICT`. A walk-in POS
  order has no customer. Options: (a) make it nullable + migration + audit
  every code path that assumes a customer; (b) a per-store "walk-in customer"
  row created once and reused; (c) a separate `pos_orders` table. This is the
  biggest decision in the release.
- No **store amount pool / balance** field anywhere. Need a
  `store_balances` ledger (append-only, like `stock_movements`) or a running
  `Store.cash_balance` column with a movements table. Ledger is the
  clean-code choice; confirm.
- **Payment capture is a stub.** Card / local-wallet flows: do they actually
  integrate a PSP now, or is only **Cash** wired end-to-end this release and
  Card/Wallet are "record intent, mark unpaid/pending"? (Working assumption:
  only Cash completes; Card/Wallet persist as `PENDING` and are out of scope
  for real capture.)
- Order **state machine**: a cash POS sale is effectively immediately
  `CONFIRMED`/`DELIVERED`. Which terminal state? Does it skip the delivery
  states entirely? Existing `_ALLOWED_TRANSITIONS` may need a POS path.
- Which **roles** can create a POS order and take cash — `STORE_EMPLOYEE`
  upward? (POS is a cashier action, so probably yes; confirm.)

**Backend plan (once Q9–Q13 answered):**
1. Enum `PaymentMethod` (`CASH`, `CARD`, `WALLET_INSTAPAY`, `WALLET_VODAFONE`)
   and `PaymentStatus` (`PENDING`, `PAID`, `FAILED`, `REFUNDED`) in enums.
2. Model `app/models/pos_order.py` **or** extended `Order` (per Q9) with:
   `origin` (`CUSTOMER` / `STORE_POS`), `payment_method`, `payment_status`,
   `cashier_user_id`, `receipt_number` (per-store sequence),
   `paid_at`. Line items reuse the `OrderItem` snapshot pattern.
3. Model `app/models/store_cash_movement.py` — append-only ledger:
   `store_id`, `amount`, `direction` (`IN`/`OUT`), `source`
   (`POS_CASH_SALE` / `ADJUSTMENT` / …), `order_id`, `created_at`. Never
   UPDATE. Store's current pool = `SUM(signed amount)`, or a cached column
   updated in the same transaction.
4. Service `app/services/pos_order_service.py`:
   - price the cart with `PricingService.quote_cart` (server-side money only —
     the keypad in the UI is display, never trusted)
   - `InventoryService.decrement_for_order` for stock (reuse — do not
     reimplement)
   - on **Cash**: set `payment_status=PAID`, `paid_at=now`, write a
     `store_cash_movement` IN row for `total`, allocate a `receipt_number`,
     set the order to its POS terminal state, audit
     `ORDER_CREATED` + a new `POS_CASH_TAKEN` action.
   - on **Card/Wallet**: persist `payment_status=PENDING`, no cash movement,
     no completion (per Q11).
   - all of the above in one transaction; any failure rolls back so stock and
     the cash ledger can never diverge.
5. Low-stock signal: after decrement, compare `stock_quantity` to
   `low_stock_threshold` / `reorder_point` and emit a notification/event.
   Delivery mechanism for notifications is a known V2 gap — for this release,
   surface it in the inventory report / an `ai_actions`-style row, or a
   simple `store_alerts` table (Q12).
6. Receipt: `GET /stores/me/pos-orders/{id}/receipt` returning a structured
   receipt payload (store, lines, totals, payment method, receipt number,
   timestamp). PDF rendering is optional/out of scope unless the owner wants it.
7. Routes `app/api/v1/pos_order_routes.py`, prefix `/stores/me/pos-orders`:
   `POST` (create + pay), `GET` list, `GET /{id}`, `GET /{id}/receipt`.
   Mount in `router.py`. Alembic migration for all new tables/enums/columns.
8. Extend `GET /stores/me` or an entitlements/summary endpoint with the
   current cash pool balance.

**Flutter plan:**
- `mobile_app/lib/api/pos_order_api.dart`.
- `mobile_app/lib/store/store_pos_screen.dart` — the layout from
  `ref_create_order.png`: product grid (store's own products, search box),
  running order list on the left with qty controls and a line note, running
  total, **Go to payment** button.
- `mobile_app/lib/store/store_pos_payment_screen.dart` — three method tiles
  (Cash, Card, Local wallet → InstaPay / Vodafone Cash). Cash → confirm →
  success screen showing the receipt + "new order". Card/Wallet → record and
  show "pending" (per Q11).
- `store_drawer.dart`: add a **Create Orders** tile
  (`Icons.point_of_sale_outlined`) → `store_pos_screen.dart`. Tier-gated per
  Feature C. Per the owner's note, tapping the tab "takes you to the
  reference image" — i.e. the screen is built to match that screenshot.

**Tests:** service unit tests (cash completes + ledger row + stock decrement
in one tx; rollback on stock failure leaves no cash row; card/wallet stay
pending); integration test for the full POST create+cash flow asserting DB
state (order, order_items, stock_movements, store_cash_movement, receipt
number); a low-stock-threshold crossing test; `flutter analyze` clean; one
live click-through with the owner.

---

## 5. Phase order

1. **Thinking phase** (five epochs) → `03_thinking_log.md`, and
   `02_open_questions.md` filled and **answered by the owner**.
2. **Config & permissions**: add the new settings, `.env.example` entries,
   `Permission` / `AuditAction` / enum members, and the Claude config
   allow-list entries. Migration scaffolding.
3. **Feature C (tiers)** first — it gates the drawer entries the other two
   store features add, so building it first avoids rework.
4. **Feature B (Campaigns)** — smallest new surface, no money, good warm-up
   for the new-domain pattern.
5. **Feature D (POS / Create Orders)** — largest; depends on the schema
   decisions and touches money + inventory.
6. **Feature A (Voice)** — independent of the store features; can be done in
   parallel by a separate pass, but sequence it last so the risky
   provider/storage decisions do not block the rest.
7. **Testing phase**: full `pytest` (Docker Postgres up), `flutter analyze`,
   targeted `flutter` widget tests, then a guided live end-to-end with the
   owner covering each feature once. Re-seed demo data afterwards.
8. **Docs**: `PROJECT_MEMORY.md`, `ARCHITECTURE.md` (new sections / lift the
   §15 voice deferral), and this folder's `04_build_log.md`.

## 6. Definition of done (per feature)

- `ruff` / `black` / `mypy` clean; layering respected; no cross-domain model imports.
- Alembic migration included and runs clean on a throwaway DB.
- Unit + integration tests added and green; `flutter analyze` clean.
- Secrets never logged or returned; new write paths audited; tenancy scoped.
- Paid-tier endpoints enforce the tier server-side, not just in the UI.
- `PROJECT_MEMORY.md` updated; this folder's build log updated.
- One live end-to-end pass with the owner.
