"""Delivery settings API contracts — Section 13.

The client never sends a fee or a total; it only configures (store side) or asks
(customer side).
"""

from __future__ import annotations

import uuid
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field


class DeliverySettingsRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    enabled: bool
    delivery_fee: Decimal = Field(default=Decimal("0.00"), ge=0, le=Decimal("999999.99"))
    minimum_order_amount: Decimal | None = Field(
        default=None, ge=0, le=Decimal("9999999.99")
    )
    estimated_delivery_minutes: int | None = Field(default=None, gt=0, le=10080)
    service_area: str | None = Field(default=None, max_length=2000)


class DeliverySettingsResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    store_id: uuid.UUID
    enabled: bool
    delivery_fee: Decimal
    minimum_order_amount: Decimal | None
    estimated_delivery_minutes: int | None
    service_area: str | None


class DeliveryQuoteResponse(BaseModel):
    """Server-computed delivery outcome for a given order value."""

    store_id: uuid.UUID
    available: bool
    fee: Decimal
    free_above: Decimal | None
    estimated_delivery_minutes: int | None
