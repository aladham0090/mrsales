"""Combo API contracts (Items/Batches/Combos round).

`store_id` never appears in a request body. A combo's component lines are
submitted as a single list on create/update, same "replace the set" shape as
`BatchCreateRequest.recipe`. There is deliberately no `stock_quantity` field
anywhere here — availability is always derived live from component products.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class _StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class ComboItemLine(_StrictModel):
    product_id: uuid.UUID
    quantity: Decimal = Field(default=Decimal("1"), gt=0)


class ComboCreateRequest(_StrictModel):
    name: str = Field(min_length=1, max_length=200)
    price: Decimal = Field(ge=0, le=Decimal("9999999999.99"))
    currency: str = Field(default="EGP", min_length=3, max_length=3)
    is_active: bool = True
    components: list[ComboItemLine] = Field(min_length=2)

    @field_validator("currency")
    @classmethod
    def _upper(cls, value: str) -> str:
        return value.strip().upper()


class ComboUpdateRequest(_StrictModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    price: Decimal | None = Field(default=None, ge=0, le=Decimal("9999999999.99"))
    is_active: bool | None = None
    # Omitted => components unchanged; provided => the whole set is replaced.
    components: list[ComboItemLine] | None = Field(default=None, min_length=2)


class ComboItemLineResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    product_id: uuid.UUID
    quantity: Decimal


class ComboResponse(BaseModel):
    """Built explicitly by `to_combo_response()` (app/api/v1/combo_routes.py),
    never `model_validate(combo)` directly — the ORM relationship is named
    `Combo.items`, not `components`, and `available_quantity` is derived,
    not a column."""

    id: uuid.UUID
    store_id: uuid.UUID
    name: str
    price: Decimal
    currency: str
    is_active: bool
    deleted_at: datetime | None
    components: list[ComboItemLineResponse]
    # Derived, not stored: min(floor(component.stock_quantity / line.quantity))
    # across all components — how many combos could be sold right now.
    available_quantity: Decimal | None = None
    created_at: datetime
    updated_at: datetime
