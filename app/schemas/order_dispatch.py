"""Delivery dispatch API contracts (V1.0.0.5).

A dispatch is created by the server when a customer places a delivery order;
delivery agents only ever read the queue, claim, and advance status.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict

from app.core.enums import DispatchStatus, OrderStatus


class OrderDispatchResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    order_id: uuid.UUID
    store_id: uuid.UUID
    assigned_user_id: uuid.UUID | None
    status: DispatchStatus
    shipping_address: str | None
    note: str | None
    claimed_at: datetime | None
    picked_up_at: datetime | None
    delivered_at: datetime | None
    cancelled_at: datetime | None
    created_at: datetime


class DispatchOrderSummary(BaseModel):
    """The bits of the underlying customer order a courier needs to see."""

    order_id: uuid.UUID
    order_status: OrderStatus
    total: Decimal
    currency: str
    item_count: int
    shipping_address: str | None


class DispatchWithOrderResponse(BaseModel):
    dispatch: OrderDispatchResponse
    order: DispatchOrderSummary


class DispatchAdvanceRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # Only PICKED_UP or DELIVERED are valid targets here; CLAIM has its own
    # endpoint and CANCELLED is driven by the order lifecycle.
    to_status: DispatchStatus
