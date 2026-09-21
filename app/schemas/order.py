"""Order API contracts — Section 16.

The client never sends a price. `OrderCreateRequest` carries only product ids,
quantities, and the idempotency key; every money figure on `OrderResponse` is
computed server-side by `PricingService` and copied verbatim onto the order.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

from app.core.enums import OrderStatus, PaymentMethod
from app.schemas.pricing import CartLineInput


class OrderCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    store_id: uuid.UUID
    items: list[CartLineInput] = Field(min_length=1, max_length=100)
    delivery_requested: bool = False
    session_id: uuid.UUID | None = None
    shipping_address: str | None = Field(default=None, max_length=1000)
    # Payment-photo-verification round: defaults to CASH (today's only
    # behaviour before this round). A WALLET_* choice does not change order
    # creation itself — the order is still created PENDING immediately —
    # it only changes what the customer app does next (see OrderResponse).
    payment_method: PaymentMethod = PaymentMethod.CASH
    # Client-generated, required: what makes a retried submit safe (Section 16).
    idempotency_key: str = Field(min_length=1, max_length=128)


class OrderItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    product_id: uuid.UUID
    product_name_snapshot: str
    unit_price_snapshot: Decimal
    quantity: int
    discount_snapshot: Decimal
    line_total: Decimal


class OrderResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    customer_id: uuid.UUID
    store_id: uuid.UUID
    session_id: uuid.UUID | None
    status: OrderStatus
    subtotal: Decimal
    discount_total: Decimal
    delivery_fee: Decimal
    total: Decimal
    currency: str
    shipping_address: str | None
    payment_method: PaymentMethod
    payment_verified_at: datetime | None
    completed_at: datetime | None
    cancelled_at: datetime | None
    created_at: datetime
    items: list[OrderItemResponse]


class OrderStatusUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: OrderStatus
