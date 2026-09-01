# V1.0.0.4 — Open questions (must be answered before the dependent phase)

Status key: ❓ open · ✅ answered · ⏭️ deferred by owner

---

## Feature A — Voice

**Q1 ⏭️ DEFERRED (owner, 2026-08-30).** "You'll provide a key / decide
later." → **Feature A is on hold.** Build Features B, C, D first. Do not add
audio packages or the voice route until the owner picks a provider and
supplies any key. The existing voice screens stay as-is for now.

**Q2 ⏭️ DEFERRED** with Q1.

---

## Feature B — Campaigns

**Q3 ❓ Outbound or persist-only.** Does the Campaigns form actually push to
Meta / TikTok / WhatsApp APIs now, or only persist the brief for later /
manual use? (Default assumption: **persist only**, no outbound calls.)

**Q4 ❓ Meta API key at rest.** If we store it: encrypt at rest (needs a key
in config) or store only a reference/last-4 and keep the secret elsewhere?
It will never be logged or returned in a response regardless.

**Q5 ❓ Who can manage campaigns** — `STORE_OWNER` only, or `STORE_MANAGER`
and up?

---

## Feature C — Tiers

**Q6 ✅ ANSWERED (owner, 2026-08-30).** Store account's subscription tier
gates the **store drawer**. Not the customer app.

**Q7 ✅ ANSWERED (owner, 2026-08-30).** Option (b), **no schema change**: a
store with no ACTIVE/TRIALING subscription is **free** (sees only Products,
Discounts, Locations, Subscriptions); a store with one is **paid** (sees
everything). Implement via `SubscriptionService.get_effective_tier(auth) ->
StoreTier`. Paid endpoints still enforce the tier server-side (403/402), the
drawer gate is cosmetic.

**Q8 ✅ ANSWERED (owner, 2026-08-31).** Paid drawer items are **hidden
entirely** for a free store — no greyed-out/upgrade tiles.

**Q8b ✅ ANSWERED (owner, 2026-08-31).** **Store profile stays visible for
free tier.** Free tier sees: Products, Discounts, Locations, Subscription,
**Store profile**. Everything else in the drawer (Campaigns, Assistant,
Inventory, Suppliers, Purchase orders, Staff & roles, and later Create
Orders) is paid-only.

**Q8c ✅ ANSWERED (owner, 2026-08-31).** A free store hitting a paid
endpoint gets **403 with error code `SUBSCRIPTION_REQUIRED`** (consistent
with the app's existing permission-denied style), not 402.

---

## Feature D — Create Orders (POS)

**Q9 ✅ ANSWERED (owner, 2026-08-30).** Option (c): a **separate
`pos_orders` table**, leaving `orders` and all its code paths untouched.

**Q10 ✅ ANSWERED (owner, 2026-08-31).** Append-only **`store_cash_movements`
ledger**; pool = SUM(signed amount). Surfaced on the POS screen + a
`GET /stores/me/pos-orders/summary` endpoint. Both **cash and wallet**
completions credit the pool (the pool is total takings, not just the
physical drawer).

**Q11 ✅ ANSWERED (owner, 2026-08-30).** This is a **demo**: build the
**UI for now**. Payment is done by the customer **sending money to the
number in the placeholder — 01018606778**. So the payment screen shows that
number (cash / card / local-wallet options are UI; the actual "payment" is
an out-of-band transfer to 01018606778). No PSP integration. The POS order
is recorded; on "confirm" it completes the demo flow (receipt, cash pool +,
inventory deduction) the same way regardless of which method tile was
tapped — unless the owner says otherwise. **Confirm:** does inventory
deduction + cash-pool increment still happen on confirm in the demo, or is
it purely a visual mock with no DB writes? (see Q11b)

**Q11b ✅ ANSWERED (owner, 2026-08-31).** Real DB effects on completion.

**Q11c ✅ ANSWERED (owner, 2026-08-31) — per-method behaviour:**
- **Cash** — completes immediately on confirm: `pos_order` row,
  `stock_quantity` decremented, cash pool credited with the total, a
  receipt-style table shown + a "New order" button (this is used by an
  employee at the counter).
- **Wallet (InstaPay / Vodafone Cash)** — the screen shows *our* wallet
  number **01018606778** and asks the customer to pay to it; the employee
  then taps **"Payment received"**, which completes the order exactly like
  cash (receipt, stock, pool credit). `payment_method` records which wallet.
- **Card** — navigates to a **blank placeholder page** (a real bank/PSP API
  goes here later). No order completion this release.

**Q13 ✅ ANSWERED (owner, 2026-08-31).**
- Completed POS order status: **`COMPLETED`** (its own `PosOrderStatus`
  enum; POS orders do not use the delivery state machine).
- Roles: `POS_ORDER_CREATE` — **employee tier and up** (a cashier action).
- **Void IS in scope**: a completed POS order can be voided → status
  `VOIDED`, a compensating `OUT` cash movement, and the items restocked.

**Q14 ✅ ANSWERED.** Structured JSON receipt (`GET /stores/me/pos-orders/
{id}/receipt`); the Flutter side renders it as a receipt-style table. No PDF
this release.

**Q15 ✅ ANSWERED — see Q13** (void is in scope).

**Q12 ✅ ANSWERED (owner, 2026-08-31).** No new `store_alerts` table this
pass. On POS completion the response flags any product that crossed its
`low_stock_threshold` / `reorder_point` so the cashier sees it immediately;
the existing inventory report already recomputes low-stock state. The
"order from a certain supplier" suggestion is a later item.

**Q5 (Campaigns) note:** interim decision stands — `STORE_OWNER` +
`STORE_MANAGER` manage campaigns.

**Q12 ❓ Low-stock notification sink.** There's no notification delivery in
V1. When a POS sale drops stock below threshold/reorder point, where does the
alert go — a new `store_alerts` table surfaced in the inventory report, an
`ai_actions`-style row, or just the existing report recomputing? And the
"order from a certain supplier" suggestion — is that in scope for
V1.0.0.4 or a later item?

**Q13 ❓ POS order terminal state & roles.** What status does a completed
cash sale land in (`CONFIRMED`? a new `COMPLETED`? `DELIVERED`?), does it
skip the delivery states, and which roles can ring up a sale and take cash
(`STORE_EMPLOYEE` and up?)?

**Q14 ❓ Receipt format.** Structured JSON receipt is enough, or is a
printable/PDF receipt expected in this release?

**Q15 ❓ Refund / void.** Can a cashier void or refund a completed cash POS
order in this release (which would reverse the cash movement and restock), or
is that out of scope?
