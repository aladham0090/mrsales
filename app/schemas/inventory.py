"""Inventory API contracts."""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

from app.core.enums import StockMovementReason


class _StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class StockAdjustmentRequest(_StrictModel):
    """Absolute correction: the caller states the counted quantity, never a
    delta, so a lost update cannot silently double-apply."""

    new_quantity: Decimal = Field(ge=0, le=Decimal("999999999"))
    reason_note: str | None = Field(default=None, max_length=500)


class StockMovementResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    product_id: uuid.UUID
    quantity_delta: Decimal
    reason: StockMovementReason
    reference_type: str | None
    reference_id: uuid.UUID | None
    resulting_quantity: Decimal
    notes: str | None
    created_at: datetime
