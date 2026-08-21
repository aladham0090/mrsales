"""Store location API contracts — Section 11."""

from __future__ import annotations

import uuid
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field


class _StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class LocationCreateRequest(_StrictModel):
    label: str | None = Field(default=None, max_length=120)
    address: str = Field(min_length=1, max_length=1000)
    city: str | None = Field(default=None, max_length=120)
    country: str | None = Field(default=None, max_length=120)
    latitude: Decimal | None = Field(default=None, ge=Decimal("-90"), le=Decimal("90"))
    longitude: Decimal | None = Field(
        default=None, ge=Decimal("-180"), le=Decimal("180")
    )
    is_active: bool = True


class LocationUpdateRequest(_StrictModel):
    label: str | None = Field(default=None, max_length=120)
    address: str | None = Field(default=None, min_length=1, max_length=1000)
    city: str | None = Field(default=None, max_length=120)
    country: str | None = Field(default=None, max_length=120)
    latitude: Decimal | None = Field(default=None, ge=Decimal("-90"), le=Decimal("90"))
    longitude: Decimal | None = Field(
        default=None, ge=Decimal("-180"), le=Decimal("180")
    )
    is_active: bool | None = None


class LocationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    store_id: uuid.UUID
    label: str | None
    address: str
    city: str | None
    country: str | None
    latitude: Decimal | None
    longitude: Decimal | None
    is_active: bool


class NearbyStoreResponse(BaseModel):
    """Result of a geographic lookup, used by the AI `get_nearby_stores` tool."""

    store_id: uuid.UUID
    store_name: str
    location_id: uuid.UUID
    address: str
    city: str | None
    distance_km: Decimal
