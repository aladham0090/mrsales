"""Batch API contracts (Items/Batches/Combos round).

`store_id` never appears in a request body. A batch's recipe lines are
submitted as a single list on create/update — the whole recipe is replaced
atomically rather than growing an add-one-line-at-a-time API surface, the
same "replace the set" shape as `CampaignCreateRequest.product_ids`.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field


class _StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class BatchItemLine(_StrictModel):
    item_id: uuid.UUID
    quantity_required: Decimal = Field(gt=0)


class BatchCreateRequest(_StrictModel):
    name: str = Field(min_length=1, max_length=200)
    output_product_id: uuid.UUID
    output_quantity: Decimal = Field(gt=0)
    is_active: bool = True
    recipe: list[BatchItemLine] = Field(min_length=1)


class BatchUpdateRequest(_StrictModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    output_product_id: uuid.UUID | None = None
    output_quantity: Decimal | None = Field(default=None, gt=0)
    is_active: bool | None = None
    # Omitted => recipe unchanged; provided => the whole recipe is replaced.
    recipe: list[BatchItemLine] | None = Field(default=None, min_length=1)


class BatchProduceRequest(_StrictModel):
    """Run the recipe `runs` times: consumes runs * quantity_required from
    each recipe item and credits runs * output_quantity onto the output
    product."""

    runs: int = Field(default=1, ge=1, le=100000)


class BatchItemLineResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    item_id: uuid.UUID
    quantity_required: Decimal


class BatchResponse(BaseModel):
    """Built explicitly by `to_batch_response()` (app/api/v1/batch_routes.py),
    never `model_validate(batch)` directly — the ORM relationship is named
    `Batch.recipe_lines`, not `recipe`."""

    id: uuid.UUID
    store_id: uuid.UUID
    name: str
    output_product_id: uuid.UUID
    output_quantity: Decimal
    is_active: bool
    deleted_at: datetime | None
    recipe: list[BatchItemLineResponse]
    created_at: datetime
    updated_at: datetime


class BatchProductionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    store_id: uuid.UUID
    batch_id: uuid.UUID
    runs: int
    output_quantity_produced: Decimal
    created_by_user_id: uuid.UUID | None
    created_at: datetime
