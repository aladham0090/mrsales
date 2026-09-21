"""In-store POS order API contracts (V1.0.0.4).

The client sends only product ids + quantities + a payment method + an
idempotency key. Every money figure on the response is `PricingService`'s
output, copied onto the order.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.core.enums import PaymentMethod, PosOrderStatus
from app.schemas.pricing import CartLineInput

# The store wallet number shown on the wallet payment screen. A placeholder
# for the demo; a real per-store payout detail would replace this later.
DEMO_WALLET_NUMBER = "01018606778"


class PosComboLineInput(BaseModel):
    """A combo the cashier rang up (Items/Batches/Combos round). Expanded
    server-side into its component product lines before pricing — the
    combo's own price is then applied as a discount distributed across those
    specific lines so the customer pays the combo price, not the sum of the
    parts. No combo_id ever appears on the resulting PosOrderItem rows:
    every existing stock/COGS/receipt code path only ever sees real
    products, unchanged."""

    model_config = ConfigDict(extra="forbid")

    combo_id: uuid.UUID
    quantity: int = Field(ge=1, le=1000)


class PosOrderCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[CartLineInput] = Field(default_factory=list, max_length=100)
    combos: list[PosComboLineInput] = Field(default_factory=list, max_length=100)
    payment_method: PaymentMethod
    # Client-generated; makes a retried "confirm" tap safe.
    idempotency_key: str = Field(min_length=1, max_length=128)

    @model_validator(mode="after")
    def _check_not_empty(self) -> PosOrderCreateRequest:
        if not self.items and not self.combos:
            raise ValueError("At least one product or combo line is required")
        return self


class PosOrderItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    product_id: uuid.UUID
    product_name_snapshot: str
    unit_price_snapshot: Decimal
    quantity: int
    discount_snapshot: Decimal
    line_total: Decimal


class LowStockFlag(BaseModel):
    """One product this sale pushed to/below its low-stock or reorder level."""

    product_id: uuid.UUID
    name: str
    remaining_quantity: Decimal
    low_stock_threshold: Decimal | None = None
    reorder_point: Decimal | None = None


class PosOrderResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    store_id: uuid.UUID
    cashier_user_id: uuid.UUID | None
    receipt_number: int | None
    status: PosOrderStatus
    payment_method: PaymentMethod
    subtotal: Decimal
    discount_total: Decimal
    total: Decimal
    currency: str
    completed_at: datetime | None
    voided_at: datetime | None
    created_at: datetime
    items: list[PosOrderItemResponse]


class PosOrderCreateResponse(BaseModel):
    """Returned by `POST /stores/me/pos-orders`.

    For CASH / wallet + confirmed: `order.status == COMPLETED`, `receipt` is
    populated, `low_stock` lists anything that crossed a threshold. For CARD:
    `order.status == PENDING` and `pending_reason == "card_payment"` — the
    client then routes to the (stub) card page.
    """

    order: PosOrderResponse
    low_stock: list[LowStockFlag] = Field(default_factory=list)
    pending_reason: str | None = None
    wallet_number: str | None = None


class PosReceiptLine(BaseModel):
    name: str
    quantity: int
    unit_price: Decimal
    discount: Decimal
    line_total: Decimal


class PosReceiptResponse(BaseModel):
    """Structured receipt the Flutter side renders as a table."""

    receipt_number: int | None
    store_name: str
    status: PosOrderStatus
    payment_method: PaymentMethod
    cashier_name: str | None
    issued_at: datetime | None
    currency: str
    lines: list[PosReceiptLine]
    subtotal: Decimal
    discount_total: Decimal
    total: Decimal


class PosCashSummaryResponse(BaseModel):
    """The store's current cash pool — SUM of the cash-movement ledger."""

    currency: str
    pool_balance: Decimal
    completed_orders_today: int
    total_taken_today: Decimal
