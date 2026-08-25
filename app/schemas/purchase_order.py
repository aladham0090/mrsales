"""Purchase order API contracts.

The client never sends a total: it carries product ids, quantities and (at
most) a per-line cost override; every money figure is recomputed server-side,
the same rule as order creation.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

from app.core.enums import PurchaseOrderPaymentStatus, PurchaseOrderStatus


class _StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class PurchaseOrderLineInput(_StrictModel):
    product_id: uuid.UUID
    quantity: Decimal = Field(gt=0, le=Decimal("999999999"))
    # Optional override; otherwise the current product_suppliers cost is used.
    unit_cost: Decimal | None = Field(default=None, ge=0, le=Decimal("9999999999"))


class PurchaseOrderCreateRequest(_StrictModel):
    """`store_id` is deliberately absent: it comes from the authenticated token."""

    supplier_id: uuid.UUID
    items: list[PurchaseOrderLineInput] = Field(min_length=1, max_length=200)
    tax_total: Decimal = Field(default=Decimal("0.00"), ge=0, le=Decimal("9999999999"))
    due_date: date | None = None
    expected_delivery_date: date | None = None
    notes: str | None = Field(default=None, max_length=2000)


class PurchaseOrderReceiveLineInput(_StrictModel):
    item_id: uuid.UUID
    quantity_received_now: Decimal = Field(gt=0, le=Decimal("999999999"))


class PurchaseOrderReceiveRequest(_StrictModel):
    lines: list[PurchaseOrderReceiveLineInput] = Field(min_length=1, max_length=200)


class PurchaseOrderPaymentRequest(_StrictModel):
    amount: Decimal = Field(gt=0, le=Decimal("9999999999"))
    method: str | None = Field(default=None, max_length=32)
    notes: str | None = Field(default=None, max_length=2000)


class PurchaseOrderItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    product_id: uuid.UUID
    quantity_ordered: Decimal
    quantity_received: Decimal
    unit_cost: Decimal
    line_total: Decimal


class PurchaseOrderPaymentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    amount: Decimal
    paid_at: datetime
    method: str | None
    notes: str | None


class PurchaseOrderResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    store_id: uuid.UUID
    supplier_id: uuid.UUID
    po_number: str
    status: PurchaseOrderStatus
    payment_status: PurchaseOrderPaymentStatus
    subtotal: Decimal
    tax_total: Decimal
    total_cost: Decimal
    amount_paid: Decimal
    remaining_amount: Decimal
    due_date: date | None
    expected_delivery_date: date | None
    sent_at: datetime | None
    received_at: datetime | None
    notes: str | None
    created_at: datetime
    updated_at: datetime
    items: list[PurchaseOrderItemResponse] = []


class PurchaseOrderDetailResponse(PurchaseOrderResponse):
    payments: list[PurchaseOrderPaymentResponse] = []
