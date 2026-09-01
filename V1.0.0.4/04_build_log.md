# V1.0.0.4 — Build log

## Decisions locked (owner, 2026-08-30)

| # | Decision |
|---|---|
| Voice (Feature A) | **Deferred.** Owner supplies a provider/key later. Do not touch voice screens or add audio packages this release. |
| Tiers (Feature C) | Store subscription tier gates the **store drawer**. "Free" = no ACTIVE/TRIALING subscription. **No schema change.** Paid endpoints also enforce server-side. |
| POS (Feature D) | Separate **`pos_orders`** + `pos_order_items` tables; `orders` untouched. Append-only **`store_cash_movements`** ledger (pool = SUM). `PosOrderStatus` = PENDING / COMPLETED / VOIDED. `PaymentMethod` = CASH / CARD / WALLET_INSTAPAY / WALLET_VODAFONE. Roles: `POS_ORDER_CREATE` (employee+); paid-tier only (`StoreFeature.POS_ORDERS`). **Cash** completes on confirm (receipt table + "New order" button, stock decremented, pool credited). **Wallet** shows our number **01018606778**, employee taps "Payment received" → completes like cash (pool credited too). **Card** → blank placeholder page, no completion. **Void** in scope → status VOIDED + compensating OUT cash movement + restock. Low-stock: flagged in the completion response, no new alerts table. Receipt = structured JSON (`GET .../receipt`). |
| Campaigns (Feature B) — the workflow | On form submit, the workflow feeds the store's chosen products + daily budget + target audience + duration into the existing **LLM provider (Gemini key in `.env`)** and generates **ad creative text**: headline, primary text, description, call-to-action, and a targeting summary. Stored on the campaign, shown back in the app. **No real Meta/TikTok posting.** |
| Campaigns — execution | **Synchronous.** `POST /campaigns` runs the generation inline; the response carries the finished creative. One LLM call per submit. |

## Open (non-blocking)

- Q4: Meta API key at rest — encrypt vs. store reference/last-4. Interim: store
  in a dedicated column, never logged, never returned in any response body.
- Q5: which roles manage campaigns — interim: `STORE_OWNER` + `STORE_MANAGER`.
- Q10/Q12: store cash pool shape (ledger vs. column) and low-stock alert sink —
  decided when Feature D starts.

---

## Progress

### Feature B — Campaigns  —  backend DONE (2026-08-31), Flutter pending

**Owner add-on (2026-08-31):** the form is a *workflow*. On submit it feeds
the store's chosen products + budget + audience + duration into the existing
LLM provider (Gemini key in `.env`) and generates **ad creative text**
(headline, primary text, description, CTA, targeting summary, hashtags),
returned synchronously in the create response. No Meta/TikTok posting.

Backend delivered:
- `app/core/enums.py` — `StoreTier`, `CampaignStatus`, 4 `CAMPAIGN_*` audit actions.
- `app/core/permissions.py` — `CAMPAIGN_MANAGE` (OWNER+MANAGER), `POS_ORDER_CREATE`
  (EMPLOYEE+); both added to `WRITE_PERMISSIONS`.
- `app/models/campaign.py` — `campaigns` + `campaign_products`. `meta_api_key`
  in its own column, never serialised. `ad_creative` JSONB. Full CHECK set.
- `alembic/versions/f3a8d51c9b64_add_campaigns.py` — applied clean to the
  running DB (head is now `f3a8d51c9b64`).
- `app/schemas/campaign.py` — request mirrors the 9-field form; response omits
  `meta_api_key`, exposes `has_meta_key`; `AdCreative` sub-schema;
  `TARGET_AUDIENCE_PLACEHOLDER` shared with the client.
- `app/repositories/campaign_repository.py` — tenant-scoped, eager-loaded
  reads (`populate_existing=True` so a product-set swap is reflected).
- `app/ai/prompts/campaign_ad.py` + `app/ai/campaign_ad_writer.py` — the
  generation step. Asks the LLM for strict JSON, parses fenced/chatty
  replies, and falls back to a deterministic template if the provider is
  down or the reply is unusable — so a campaign is always created.
- `app/services/campaign_service.py` — the workflow: validate the store owns
  every advertised product → generate → persist campaign + links + creative
  → audit → commit, one transaction. Plus edit (DRAFT/SCHEDULED only),
  status lifecycle, and `regenerate_creative`.
- `app/api/v1/campaign_routes.py` + mounted in `router.py`. Endpoints:
  `POST /campaigns`, `GET /campaigns`, `GET /campaigns/{id}`,
  `PATCH /campaigns/{id}`, `POST /campaigns/{id}/regenerate`,
  `PATCH /campaigns/{id}/status`. All gated by `campaign:manage`.

Tests (all green, 22 total):
- `tests/unit/test_campaign_ad_writer.py` (6) — JSON parse, fenced extraction,
  fallback on non-JSON, fallback on provider exception, length clamping.
- `tests/unit/test_campaign_pos_permissions.py` (3) — RBAC placement.
- `tests/integration/test_campaign_service.py` (7) — create+generate+scope,
  foreign-product reject, inactive-product reject, cross-store 404,
  update+replace-products+clear-secret, status lifecycle + invalid
  transition, regenerate.
- `tests/api/test_campaign_routes.py` (7) — 401/403 gating, employee denied,
  manager allowed, foreign product 422, CRUD+status round trip, 404. Ad
  provider monkeypatched to a scripted mock — no network.

Live smoke test against the running Gemini API: a real store submitted a
2-product brief and Gemini returned usable ad copy with the actual product
names/prices and CTA "Order on WhatsApp"; `meta_api_key` confirmed absent
from every response body and present in the DB row.

Flutter (delivered 2026-08-31):
- `mobile_app/lib/api/campaign_api.dart` — `Campaign`, `AdCreative`,
  `CampaignProductSummary` models + `CampaignApi` (list / get / create /
  update / regenerate / setStatus). `kTargetAudiencePlaceholder` mirrors the
  backend constant.
- `mobile_app/lib/store/store_campaigns_screen.dart`:
  - list of campaign cards (name, status badge, headline preview, budget /
    duration / product-count pills)
  - `_CampaignFormSheet` — the 9-field brief: product multi-select
    (`CheckboxListTile` list of the store's own active products), daily
    budget, target audience (with the placeholder), run days, Meta API key
    (obscured), Facebook / Instagram / TikTok handles, WhatsApp number, plus
    an optional campaign name. Submits and the create response carries the
    generated ad.
  - `_CampaignDetailScreen` — full generated-ad preview (headline, body,
    description, CTA chip, hashtags, targeting summary, which model produced
    it), advertised-product list, channel list (Meta key shown only as "On
    file"), and lifecycle buttons: Regenerate ad (DRAFT/SCHEDULED), Launch
    now, End campaign, Cancel — each calling the matching endpoint.
- `mobile_app/lib/store/store_drawer.dart` — new "Grow" section with a
  **Campaigns** tile (`Icons.campaign_outlined`) → `StoreCampaignsScreen`.
  Not yet tier-gated; that is wired when Feature C lands.

Uses only packages already in `pubspec.yaml` (provider, fluttertoast,
http via ApiClient). No new dependency added.

---

### Feature C — Tier-gated sidebar  —  backend + Flutter DONE (2026-08-31)

**Decisions (owner):** store subscription tier gates the store drawer;
"free" = no ACTIVE/TRIALING in-window subscription (no schema change); paid
drawer items **hidden entirely** for free tier; **Store profile stays
visible** on free tier; a free store hitting a paid endpoint gets **403
`SUBSCRIPTION_REQUIRED`** (not 402).

Backend delivered:
- `app/core/enums.py` — `StoreTier` (FREE / PAID) already added with Feature B.
- `app/core/entitlements.py` — `StoreFeature` enum (12 keys), `FREE_TIER_FEATURES`
  (products, discounts, locations, subscription, store_profile),
  `features_for_tier`, `tier_allows`. One source of truth for the guard and
  the endpoint.
- `app/core/exceptions.py` — `SubscriptionRequiredException` (403,
  `SUBSCRIPTION_REQUIRED`, subclasses `ForbiddenException`).
- `app/services/subscription_service.py` — `get_effective_tier(auth)` (PAID
  iff `get_current()` returns a live sub) and `get_entitlements(auth)`.
- `app/dependencies.py` — `require_paid_feature(feature)` (tier only) and
  `require_permission_and_paid_feature(permission, feature)` (role first,
  then tier — so an employee gets PERMISSION_DENIED, a free-tier owner gets
  SUBSCRIPTION_REQUIRED).
- `app/schemas/subscription.py` — `EntitlementsResponse {tier, features[]}`.
- `app/api/v1/store_routes.py` — `GET /stores/me/entitlements`.
- `app/api/v1/campaign_routes.py` — every route now uses
  `require_permission_and_paid_feature(CAMPAIGN_MANAGE, CAMPAIGNS)`, so
  Feature B's endpoints are paid-only.
- **No migration** (tier is derived, not stored).

Tests (all green):
- `tests/integration/test_store_entitlements.py` (7) — free by default; ACTIVE
  and TRIALING → PAID; CANCELLED/EXPIRED/PAST_DUE → FREE; expired window →
  FREE; feature-set contents for both tiers.
- `tests/api/test_store_entitlements_route.py` (3) — needs store session;
  free vs paid feature lists over HTTP.
- `tests/api/test_campaign_routes.py` — updated: `paid_subscription_factory`
  added to the tests that need a working campaign; new
  `test_free_tier_store_cannot_use_campaigns` (403 SUBSCRIPTION_REQUIRED,
  `details.feature == "campaigns"`) and `test_employee_is_denied_by_role_
  before_tier` (PERMISSION_DENIED even on a paid plan).
- `tests/conftest.py` — new `paid_subscription_factory` fixture.

Live smoke test: `demo-store-4` (no subscription) →
`GET /stores/me/entitlements` returns `{tier: FREE, features: [discounts,
locations, products, store_profile, subscription]}`; `GET /campaigns` →
403 `SUBSCRIPTION_REQUIRED`.

Flutter (delivered 2026-08-31):
- `mobile_app/lib/api/entitlements_api.dart` — `StoreFeature` key constants
  (mirror the backend enum), `StoreEntitlements {tier, features, can()}` with
  a `freeFallback()` default, `EntitlementsApi.fetch()`.
- `mobile_app/lib/state/auth_state.dart` — holds `storeEntitlements`,
  `refreshStoreEntitlements()` called after store login / register / restore,
  reset to the free fallback on sign-out. `storeCan(feature)` helper.
- `mobile_app/lib/store/store_drawer.dart` — rebuilt as a tier-aware list:
  each tile is behind `ent.can(<feature>)`, and a section with no visible
  tiles is dropped. Free tier shows Products / Discounts / Locations /
  Subscription / Store profile only. `flutter analyze`: clean.

---

### Feature D — Create Orders / in-store POS  —  backend + Flutter DONE (2026-08-31)

**Decisions (owner):** separate `pos_orders` table; `PosOrderStatus` =
PENDING / COMPLETED / VOIDED. Cash completes on confirm; wallet shows our
number **01018606778**, employee taps "Payment received" → completes like
cash (both credit the pool); card → blank placeholder page, order PENDING.
Real DB effects on completion. Void is in scope. Low-stock flagged in the
completion response (no new alerts table). `POS_ORDER_CREATE` = employee
tier+; paid-plan only.

Backend delivered:
- `app/core/enums.py` — `PosOrderStatus`, `PaymentMethod` (CASH / CARD /
  WALLET_INSTAPAY / WALLET_VODAFONE), `CashMovementDirection`,
  `CashMovementSource`, 3 `POS_ORDER_*` audit actions.
- `app/models/pos_order.py` — `pos_orders` + `pos_order_items`. No
  `customer_id`. Per-store `receipt_number` sequence; per-store
  `idempotency_key` unique. Full CHECK set (money identity, non-negative,
  line-total consistency).
- `app/models/store_cash_movement.py` — append-only `store_cash_movements`
  ledger; pool = SUM(signed). `signed_amount` helper.
- `alembic/versions/a4c9e7f2b108_add_pos_orders_and_cash_movements.py` —
  applied (head is now `a4c9e7f2b108`).
- `app/schemas/pos_order.py` — request (items + method + idempotency_key
  only), `PosOrderCreateResponse {order, low_stock, pending_reason,
  wallet_number}`, `PosReceiptResponse`, `PosCashSummaryResponse`.
  `DEMO_WALLET_NUMBER = "01018606778"`.
- `app/repositories/pos_order_repository.py` — tenant-scoped POS reads +
  `next_receipt_number`, today's counts/totals; `StoreCashMovementRepository`
  with `pool_balance` (SUM CASE signed).
- `app/services/pos_order_service.py` — `create` (price via
  `PricingService.quote_cart`, idempotent by key; cash/wallet complete
  atomically: `InventoryService.decrement_for_order` + one IN cash movement +
  receipt number + audit, one transaction; card stays PENDING with no side
  effects), `void` (restock + compensating OUT movement + status VOIDED),
  `cash_summary`, low-stock flag computation. Does NOT call `rollback()` —
  the caller's transaction boundary owns that.
- `app/api/v1/pos_order_routes.py` — prefix `/stores/me/pos-orders`, mounted.
  `POST` (create/confirm), `GET` list, `GET /summary`, `GET /{id}`,
  `GET /{id}/receipt`, `POST /{id}/void`. All gated by
  `require_permission_and_paid_feature(POS_ORDER_CREATE, POS_ORDERS)`.

Tests (all green):
- `tests/integration/test_pos_order_service.py` (11) — cash completes
  atomically (stock down, one IN movement, 2 ORDER_SOLD ledger rows, receipt
  #1); wallet completes like cash (both wallet variants); card stays PENDING
  with no side effects; stock shortfall aborts with no partial writes;
  idempotent confirm (decrement once); low-stock flagged; void reverses stock
  + pool and a second void is rejected; cannot void a pending card order;
  cross-store 404; receipt numbers increment per store.
- `tests/api/test_pos_order_routes.py` (6) — store-session required; free-tier
  employee blocked (SUBSCRIPTION_REQUIRED, `details.feature == "pos_orders"`);
  employee on a paid plan rings up a cash sale; card PENDING + wallet number
  echoed; receipt + summary + void round trip; unknown order 404.
- `tests/unit/test_campaign_pos_permissions.py` — POS perm placement + POS is
  a paid feature.
- **136-test regression sweep green** (security, unit, order service, POS
  service, campaign service, entitlements, inventory service, plus
  campaign/POS/entitlements/order routes).

Live smoke test (demo-store-2, subscribed to `pro`): cash sale →
`status=COMPLETED`, `receipt_number=1`, 2 `ORDER_SOLD` movements
(200→198→197), one `POS_SALE` IN cash movement; receipt endpoint returns the
line table; `/summary` pool = 1810.00; a CARD sale → PENDING
`pending_reason=card_payment`; a WALLET_INSTAPAY sale → COMPLETED,
`wallet_number=01018606778`; void → status VOIDED, 2 `RETURN_RESTOCK`
movements, `POS_VOID` OUT cash movement, pool reversed.

Known cosmetic issue: `InventoryService._record_movement` hardcodes
`reference_type="order"`, so POS stock movements are labelled `order` rather
than `pos_order` (the `reference_id` is still the pos_order id). Left as-is —
`InventoryService` is shared with the real customer-order flow and V1 is kept
stable; a future pass could parametrise `reference_type`.

Flutter (delivered 2026-08-31):
- `mobile_app/lib/api/pos_order_api.dart` — `PosOrder`, `PosOrderItem`,
  `PosOrderCreateResult`, `LowStockFlag`, `PosReceipt`, `PosCashSummary`
  models + `PosOrderApi` (create / receipt / summary / list / voidOrder).
  `PosPaymentMethod` constants.
- `mobile_app/lib/store/store_pos_screen.dart` — the POS layout from
  `ref_create_order.png`: product grid (store's own active products, search)
  on one side, the running order + numeric qty steppers + running total +
  "Go to payment" on the other; side-by-side ≥720px wide, stacked below.
  Cash-pool balance shown in the app bar.
- `mobile_app/lib/store/store_pos_payment_screen.dart` — three method tiles.
  Cash → confirm → `PosReceiptScreen` (receipt-style table, low-stock
  callout, "New order" button that clears the cart). Wallet → a sheet
  showing **01018606778** + "Payment received" → same receipt screen. Card →
  `_CardPaymentStubScreen` (blank placeholder), order left PENDING. One
  idempotency key per payment-screen instance, reused across retries.
- `mobile_app/lib/store/store_drawer.dart` — **Create order** tile
  (`Icons.point_of_sale_outlined`) in the Manage section, tier-gated on
  `StoreFeature.posOrders`.
- `flutter analyze`: clean (3 pre-existing `info` lints in unrelated files).
- No new pub dependency.

**Fix (2026-08-31, after first human review):**
- Bug: the POS screen loaded the product grid with `limit: 200`, but
  `/products` caps `limit` at 100 → `422 VALIDATION_ERROR` ("The request
  payload is invalid"), so the grid stayed empty and no order could be
  built. Fixed to `limit: 100` in `store_pos_screen.dart`.
- Added a real numeric keypad to the left panel (per owner request): the
  running order list now has a selectable "current line" (tap a row, or it
  auto-selects the product you just added); a 1-9 / 0 / −1 / backspace /
  Clear keypad sets that line's quantity (capped at 1000, the API max); an
  always-visible **TOTAL** bar sits above the keypad showing
  `{total} {currency}` — what the customer pays — recalculating live as
  quantities change. Per-row +/- steppers kept as a shortcut. `_Keypad`
  widget + `_OrderRow` selection state added; `flutter analyze` clean.
