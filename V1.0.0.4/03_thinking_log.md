# V1.0.0.4 — Five-epoch thinking log

Medium→high effort. Each epoch is written before the next begins. Claims are
anchored to `file:line` in the repo.

---

## Epoch 1 — Ground truth (exists / stub / missing)

### Feature A — Voice
| Piece | State | Evidence |
|---|---|---|
| Customer voice entry UI | exists, animation-only | `mobile_app/lib/voice_entry_screen.dart` — mic hero pushes `VoiceConversationScreen`, no recording |
| Voice conversation UI | exists, animation-only | `voice_conversation_screen.dart:120,123` mic/speaker `onTap: () {}`; hardcoded `'00:24'`, `'Listening...'` |
| STT integration | **empty stub** | `app/integrations/speech_to_text/__init__.py` is 0 bytes |
| TTS integration | **empty stub** | `app/integrations/text_to_speech/__init__.py` is 0 bytes |
| Voice message model support | exists | `MessageType.VOICE` in `app/core/enums.py`; `audio_reference` col on `ChatMessage`, threaded through `chat_service.py:141,150,162,171` |
| Voice route | **missing** | `chat_routes.py` has no audio endpoint; `/ask` is text in / text out |
| Flutter audio packages | **missing** | `mobile_app/pubspec.yaml` has no recorder/player/permission package |
| Deferral note | documented | `ARCHITECTURE.md:316` "Real WhatsApp/STT/TTS providers: interfaces + stub implementations only (Phase 10)" |

### Feature B — Campaigns
Entirely **missing**: no `campaigns` model, no enum, no schema, no repository,
no service, no route (`app/api/v1/router.py` has no campaign import), no
Flutter screen or API client. `store_drawer.dart` has no such tile.

### Feature C — Tiers
- `subscription_plans` exist (`app/models/subscription.py:31`) keyed by
  `code`, with `price`, `currency`, `billing_period_days`, `is_active` — **no
  `tier` column, no "free" notion.**
- `SubscriptionService` (`app/services/subscription_service.py`) has
  `list_active_plans`, `get_current_for_own_store`, `subscribe`,
  `cancel_own_subscription` — **no "effective tier" accessor.**
- No feature-visibility gating anywhere in `mobile_app/lib/store/`.
- `store_drawer.dart:21` comment: "items are not wired to real screens yet" —
  they are now wired, but there is no tier check on any of them.

### Feature D — Create Orders (POS)
| Piece | State | Evidence |
|---|---|---|
| Customer order flow | exists | `app/services/order_service.py` `_create_order_row` — prices, decrements stock, consumes discounts, one tx |
| Store-side order endpoints | read/status only | `order_routes.py` `/stores/me/orders` GET + PATCH status; **no create** |
| `orders.customer_id` | **NOT NULL, RESTRICT** | `app/models/order.py:41-45` |
| Store balance / cash pool | **missing** | no such field on `app/models/store.py` (grep: name/desc/owner/email/phone/whatsapp/status/is_active/is_verified only) |
| Payment capture | **stub** | `app/integrations/payments/__init__.py` 0 bytes; `ARCHITECTURE.md:320` "orders do not take money" |
| Inventory decrement | exists, reusable | `InventoryService.decrement_for_order` `app/services/inventory_service.py:59` |
| Product stock fields | exist | `product.py:58` `stock_quantity`, `:61` `low_stock_threshold`, `:64` `reorder_point`, `:66` `track_inventory` |
| POS Flutter screen | **missing** | no `store_pos_screen.dart`; `store_drawer.dart` has no tile |
| Reference image | provided | `V1.0.0.4/ref_create_order.png` — Odoo POS layout |

---

## Epoch 2 — Boundary & schema impact

_(to be filled during the thinking phase, before coding)_

Placeholder checklist to complete:
- Feature A: new settings (`STT_PROVIDER`, `TTS_PROVIDER`, keys), no table
  changes if `audio_reference` stays opaque; new `/chat/sessions/{id}/voice`
  route; audio store seam.
- Feature B: `campaigns` + `campaign_products` tables, `CampaignStatus` enum,
  `CAMPAIGN_MANAGE` permission, 3 `AuditAction` values, 1 migration.
- Feature C: either `subscription_plans.tier` column + `free` seed row + 1
  migration (option a), or zero schema (option b). New `StoreTier` enum
  regardless. Entitlements endpoint.
- Feature D: `PaymentMethod` + `PaymentStatus` + POS order status enum
  members; `pos_orders` (or `orders` columns) + `store_cash_movements` +
  possibly `store_alerts`; `receipt_number` sequence per store; 1–2
  migrations. Decision on `orders.customer_id` nullability.

---

## Epoch 3 — Business-logic forks

All captured in `02_open_questions.md` (Q1–Q15). None may be resolved by
assumption; the working assumptions noted there are proposals only.

---

## Epoch 4 — Sequencing & risk

_(to be filled)_ — see `01_engineered_prompt.md` §5 for the current draft
order. Riskiest steps: D-Q9 (`customer_id` nullability blast radius) and
A-Q1 (provider choice + live cost).

---

## Epoch 5 — Definition of done & review

_(to be filled)_ — see `01_engineered_prompt.md` §6.
