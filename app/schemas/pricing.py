"""Pricing contracts (Section 46).

`PriceQuote` is the only shape in which money leaves `PricingService`. Every
consumer — chat, checkout preview, order creation, reports — reads these fields
rather than recomputing anything.
"""

from __future__ import annotations

import uuid
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field


class CartLineInput(BaseModel):
    """What the client is allowed to send: an id and a quantity. No prices."""

    model_config = ConfigDict(extra="forbid")

    product_id: uuid.UUID
    quantity: int = Field(ge=1, le=1000)


class PricedLine(BaseModel):
    """Server-computed line breakdown."""

    product_id: uuid.UUID
    product_name: str
    unit_price: Decimal
    quantity: int
    line_gross: Decimal
    discount_amount: Decimal
    line_total: Decimal
    discount_id: uuid.UUID | None = None
    discount_name: str | None = None
    # Present only when a session negotiation ladder set this line's discount.
    ladder_step: int | None = None


class PriceQuote(BaseModel):
    """The authoritative price of a cart at a point in time."""

    store_id: uuid.UUID
    currency: str
    subtotal: Decimal
    discount_total: Decimal
    delivery_fee: Decimal
    total: Decimal
    delivery_requested: bool = False
    delivery_available: bool = False
    free_delivery_threshold: Decimal | None = None
    estimated_delivery_minutes: int | None = None
    lines: list[PricedLine]

    @property
    def consumed_discount_ids(self) -> list[uuid.UUID]:
        """Distinct discounts actually applied — what order creation must claim."""
        seen: list[uuid.UUID] = []
        for line in self.lines:
            if line.discount_id is not None and line.discount_id not in seen:
                seen.append(line.discount_id)
        return seen


class CartPriceRequest(BaseModel):
    """Public checkout-preview request. Deliberately carries no money fields."""

    model_config = ConfigDict(extra="forbid")

    store_id: uuid.UUID
    items: list[CartLineInput] = Field(min_length=1, max_length=100)
    delivery_requested: bool = False
    session_id: uuid.UUID | None = None
