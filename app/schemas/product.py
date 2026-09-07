"""Product API contracts — Sections 9, 10.

`store_id` never appears in a request body: it is derived from the authenticated
token (Section 29).
"""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class _StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class ProductCreateRequest(_StrictModel):
    name: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=5000)
    sku: str | None = Field(default=None, max_length=64)
    category_id: uuid.UUID | None = None
    price: Decimal = Field(ge=0, le=Decimal("9999999999.99"))
    currency: str = Field(default="EGP", min_length=3, max_length=3)
    unit_quantity: Decimal = Field(default=Decimal("1"), gt=0)
    unit_name: str = Field(default="piece", min_length=1, max_length=32)
    is_active: bool = True
    # `stock_quantity` is absent by design: stock only moves through
    # InventoryService (receipts, orders, explicit adjustments), never as a
    # free-form product field.
    low_stock_threshold: Decimal | None = Field(default=None, ge=0)
    reorder_point: Decimal | None = Field(default=None, ge=0)
    track_inventory: bool = True

    @field_validator("currency")
    @classmethod
    def _upper(cls, value: str) -> str:
        return value.strip().upper()


class ProductUpdateRequest(_StrictModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=5000)
    sku: str | None = Field(default=None, max_length=64)
    # Pass a category id to move the product; pass null to un-categorise it.
    category_id: uuid.UUID | None = Field(default=None)
    price: Decimal | None = Field(default=None, ge=0, le=Decimal("9999999999.99"))
    unit_quantity: Decimal | None = Field(default=None, gt=0)
    unit_name: str | None = Field(default=None, min_length=1, max_length=32)
    is_active: bool | None = None
    low_stock_threshold: Decimal | None = Field(default=None, ge=0)
    reorder_point: Decimal | None = Field(default=None, ge=0)
    track_inventory: bool | None = None


class ProductImageCreateRequest(_StrictModel):
    """URL/key only — binaries live in object storage (Section 10)."""

    storage_url: str = Field(min_length=1, max_length=1024)
    sort_order: int = Field(default=0, ge=0, le=1000)
    is_primary: bool = False


class ProductImageResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    storage_url: str
    sort_order: int
    is_primary: bool


class ProductResponse(BaseModel):
    """Store-side view: includes lifecycle fields the owner needs."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    store_id: uuid.UUID
    category_id: uuid.UUID | None
    name: str
    description: str | None
    sku: str | None
    price: Decimal
    currency: str
    unit_quantity: Decimal
    unit_name: str
    is_active: bool
    stock_quantity: Decimal
    low_stock_threshold: Decimal | None
    reorder_point: Decimal | None
    track_inventory: bool
    deleted_at: datetime | None
    created_at: datetime
    updated_at: datetime


class PublicProductResponse(BaseModel):
    """Customer/AI view: no internal lifecycle fields (Section 19)."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    store_id: uuid.UUID
    name: str
    description: str | None
    price: Decimal
    currency: str
    unit_quantity: Decimal
    unit_name: str
