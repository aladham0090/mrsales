"""Item API contracts (Items/Batches/Combos round).

`store_id` never appears in a request body: it is derived from the
authenticated token, matching every other store-scoped resource. There is
deliberately no `price` field — Items are never sold to a customer, only
consumed by a Batch recipe.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class _StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class ItemCreateRequest(_StrictModel):
    name: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=5000)
    sku: str | None = Field(default=None, max_length=64)
    unit_quantity: Decimal = Field(default=Decimal("1"), gt=0)
    unit_name: str = Field(default="piece", min_length=1, max_length=32)
    cost_price: Decimal | None = Field(default=None, ge=0, le=Decimal("9999999999.99"))
    currency: str = Field(default="EGP", min_length=3, max_length=3)
    is_active: bool = True
    # `stock_quantity` is absent by design, same discipline as ProductCreateRequest:
    # stock only moves through ItemInventoryService (receipts, batch
    # consumption, explicit adjustments), never as a free-form field here.
    low_stock_threshold: Decimal | None = Field(default=None, ge=0)
    track_inventory: bool = True

    @field_validator("currency")
    @classmethod
    def _upper(cls, value: str) -> str:
        return value.strip().upper()


class ItemUpdateRequest(_StrictModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=5000)
    sku: str | None = Field(default=None, max_length=64)
    unit_quantity: Decimal | None = Field(default=None, gt=0)
    unit_name: str | None = Field(default=None, min_length=1, max_length=32)
    cost_price: Decimal | None = Field(default=None, ge=0, le=Decimal("9999999999.99"))
    is_active: bool | None = None
    low_stock_threshold: Decimal | None = Field(default=None, ge=0)
    track_inventory: bool | None = None


class ItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    store_id: uuid.UUID
    name: str
    description: str | None
    sku: str | None
    unit_quantity: Decimal
    unit_name: str
    cost_price: Decimal | None
    currency: str
    is_active: bool
    deleted_at: datetime | None
    stock_quantity: Decimal
    low_stock_threshold: Decimal | None
    track_inventory: bool
    created_at: datetime
    updated_at: datetime


class ItemStockAdjustmentRequest(_StrictModel):
    """Absolute correction, same shape as the existing product stock-take
    endpoint (Section 22's `manual_adjustment`)."""

    new_quantity: Decimal = Field(ge=0)
    reason_note: str | None = Field(default=None, max_length=500)
