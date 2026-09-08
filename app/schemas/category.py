"""Category API contracts (V1.0.0.7).

`store_id` never appears in a request body: it is derived from the
authenticated token, matching every other store-scoped resource.
"""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class _StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class CategoryCreateRequest(_StrictModel):
    name: str = Field(min_length=1, max_length=120)
    sort_order: int = Field(default=0, ge=0, le=100000)
    is_active: bool = True


class CategoryUpdateRequest(_StrictModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    sort_order: int | None = Field(default=None, ge=0, le=100000)
    is_active: bool | None = None


class CategoryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    store_id: uuid.UUID
    name: str
    sort_order: int
    is_active: bool
    deleted_at: datetime | None
    created_at: datetime
    updated_at: datetime
