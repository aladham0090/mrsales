"""Discount API contracts — Section 12."""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.core.enums import DiscountType


class _StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class DiscountCreateRequest(_StrictModel):
    """`store_id` is deliberately absent: it comes from the authenticated token."""

    name: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    discount_type: DiscountType
    discount_value: Decimal = Field(gt=0, le=Decimal("1000000"))
    product_id: uuid.UUID | None = None
    start_at: datetime | None = None
    end_at: datetime | None = None
    max_uses: int | None = Field(default=None, ge=1)
    is_active: bool = True
    # Negotiation ladder (Section 12): ordered values the agent may climb.
    steps: list[Decimal] | None = Field(default=None, min_length=1, max_length=10)

    @model_validator(mode="after")
    def _check_window(self) -> DiscountCreateRequest:
        if self.end_at and self.start_at and self.end_at <= self.start_at:
            raise ValueError("end_at must be after start_at")
        return self


class DiscountUpdateRequest(_StrictModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    discount_value: Decimal | None = Field(default=None, gt=0, le=Decimal("1000000"))
    start_at: datetime | None = None
    end_at: datetime | None = None
    max_uses: int | None = Field(default=None, ge=1)
    is_active: bool | None = None
    steps: list[Decimal] | None = Field(default=None, min_length=1, max_length=10)


class DiscountResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    store_id: uuid.UUID
    product_id: uuid.UUID | None
    name: str
    description: str | None
    discount_type: DiscountType
    discount_value: Decimal
    start_at: datetime
    end_at: datetime | None
    max_uses: int | None
    current_uses: int
    is_active: bool
    steps: list[Decimal] | None
    max_step: int | None


class PublicDiscountResponse(BaseModel):
    """What a customer/agent may be told. Usage counters stay internal."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    description: str | None
    discount_type: DiscountType
    discount_value: Decimal
    product_id: uuid.UUID | None
    end_at: datetime | None


class LadderAdvanceResult(BaseModel):
    """Result of `advance_discount_step()` — always DB-sourced (Section 24)."""

    discount_id: uuid.UUID
    product_id: uuid.UUID
    session_id: uuid.UUID
    advanced: bool
    previous_step: int | None
    current_step: int
    max_step: int
    discount_type: DiscountType
    current_value: Decimal
    at_ceiling: bool
    reason: str
