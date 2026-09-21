"""Batch endpoints (Items/Batches/Combos round). Thin controllers only.

Writes (and producing a batch, which mutates stock) are gated by
`product:write`. `store_id` is always taken from the token.
"""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status

from app.core.permissions import Permission
from app.dependencies import ClientIp, DbSession, StoreAuth, require_permission
from app.models.batch import Batch, BatchProduction
from app.schemas.batch import (
    BatchCreateRequest,
    BatchItemLineResponse,
    BatchProduceRequest,
    BatchProductionResponse,
    BatchResponse,
    BatchUpdateRequest,
)
from app.schemas.common import ERROR_RESPONSES, PagedResult, SuccessResponse, ok
from app.services.batch_service import BatchService

router = APIRouter(prefix="/batches", tags=["batches"], responses=ERROR_RESPONSES)


def get_batch_service(session: DbSession) -> BatchService:
    return BatchService(session)


BatchServiceDep = Annotated[BatchService, Depends(get_batch_service)]


def to_batch_response(batch: Batch) -> BatchResponse:
    return BatchResponse(
        id=batch.id,
        store_id=batch.store_id,
        name=batch.name,
        output_product_id=batch.output_product_id,
        output_quantity=batch.output_quantity,
        is_active=batch.is_active,
        deleted_at=batch.deleted_at,
        recipe=[
            BatchItemLineResponse(item_id=line.item_id, quantity_required=line.quantity_required)
            for line in batch.recipe_lines
        ],
        created_at=batch.created_at,
        updated_at=batch.updated_at,
    )


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    response_model=SuccessResponse[BatchResponse],
    summary="Create a batch (recipe) in the caller's store",
)
async def create_batch(
    payload: BatchCreateRequest,
    service: BatchServiceDep,
    ip: ClientIp,
    auth: Annotated[StoreAuth, Depends(require_permission(Permission.PRODUCT_WRITE))],
) -> dict:
    batch = await service.create(auth, payload, ip_address=ip)
    return ok(to_batch_response(batch), message="Batch created")


@router.get(
    "",
    response_model=SuccessResponse[PagedResult[BatchResponse]],
    summary="List the caller's store batches",
)
async def list_batches(
    service: BatchServiceDep,
    auth: StoreAuth,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
    include_inactive: bool = True,
    search: str | None = None,
) -> dict:
    rows, total = await service.list_for_store(
        auth,
        limit=limit,
        offset=offset,
        include_inactive=include_inactive,
        search=search,
    )
    return ok(
        PagedResult(
            items=[to_batch_response(b) for b in rows],
            total=total,
            limit=limit,
            offset=offset,
        )
    )


@router.get(
    "/{batch_id}",
    response_model=SuccessResponse[BatchResponse],
    summary="Get a batch owned by the caller's store",
)
async def get_batch(batch_id: UUID, service: BatchServiceDep, auth: StoreAuth) -> dict:
    batch = await service.get(auth, batch_id)
    return ok(to_batch_response(batch))


@router.patch(
    "/{batch_id}",
    response_model=SuccessResponse[BatchResponse],
    summary="Update a batch owned by the caller's store",
)
async def update_batch(
    batch_id: UUID,
    payload: BatchUpdateRequest,
    service: BatchServiceDep,
    ip: ClientIp,
    auth: Annotated[StoreAuth, Depends(require_permission(Permission.PRODUCT_WRITE))],
) -> dict:
    batch = await service.update(auth, batch_id, payload, ip_address=ip)
    return ok(to_batch_response(batch), message="Batch updated")


@router.delete(
    "/{batch_id}",
    response_model=SuccessResponse[None],
    summary="Soft-delete a batch",
)
async def delete_batch(
    batch_id: UUID,
    service: BatchServiceDep,
    ip: ClientIp,
    auth: Annotated[StoreAuth, Depends(require_permission(Permission.PRODUCT_WRITE))],
) -> dict:
    await service.soft_delete(auth, batch_id, ip_address=ip)
    return ok(None, message="Batch deleted")


@router.post(
    "/{batch_id}/produce",
    response_model=SuccessResponse[BatchProductionResponse],
    summary="Run this batch's recipe, consuming item stock and crediting the output product",
)
async def produce_batch(
    batch_id: UUID,
    payload: BatchProduceRequest,
    service: BatchServiceDep,
    ip: ClientIp,
    auth: Annotated[StoreAuth, Depends(require_permission(Permission.PRODUCT_WRITE))],
) -> dict:
    production: BatchProduction = await service.produce(
        auth, batch_id, payload.runs, ip_address=ip
    )
    return ok(
        BatchProductionResponse.model_validate(production),
        message="Batch produced",
    )
