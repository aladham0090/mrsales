"""Combo endpoints (Items/Batches/Combos round). Thin controllers only.

Writes are gated by `product:write`. `store_id` is always taken from the
token. `available_quantity` is computed per response, not stored.
"""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status

from app.core.permissions import Permission
from app.dependencies import ClientIp, DbSession, StoreAuth, require_permission
from app.models.combo import Combo
from app.schemas.combo import (
    ComboCreateRequest,
    ComboItemLineResponse,
    ComboResponse,
    ComboUpdateRequest,
)
from app.schemas.common import ERROR_RESPONSES, PagedResult, SuccessResponse, ok
from app.services.combo_service import ComboService

router = APIRouter(prefix="/combos", tags=["combos"], responses=ERROR_RESPONSES)


def get_combo_service(session: DbSession) -> ComboService:
    return ComboService(session)


ComboServiceDep = Annotated[ComboService, Depends(get_combo_service)]


async def to_combo_response(service: ComboService, combo: Combo) -> ComboResponse:
    return ComboResponse(
        id=combo.id,
        store_id=combo.store_id,
        name=combo.name,
        price=combo.price,
        currency=combo.currency,
        is_active=combo.is_active,
        deleted_at=combo.deleted_at,
        components=[
            ComboItemLineResponse(product_id=line.product_id, quantity=line.quantity)
            for line in combo.items
        ],
        available_quantity=await service.available_quantity(combo),
        created_at=combo.created_at,
        updated_at=combo.updated_at,
    )


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    response_model=SuccessResponse[ComboResponse],
    summary="Create a combo in the caller's store",
)
async def create_combo(
    payload: ComboCreateRequest,
    service: ComboServiceDep,
    ip: ClientIp,
    auth: Annotated[StoreAuth, Depends(require_permission(Permission.PRODUCT_WRITE))],
) -> dict:
    combo = await service.create(auth, payload, ip_address=ip)
    return ok(await to_combo_response(service, combo), message="Combo created")


@router.get(
    "",
    response_model=SuccessResponse[PagedResult[ComboResponse]],
    summary="List the caller's store combos",
)
async def list_combos(
    service: ComboServiceDep,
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
            items=[await to_combo_response(service, c) for c in rows],
            total=total,
            limit=limit,
            offset=offset,
        )
    )


@router.get(
    "/{combo_id}",
    response_model=SuccessResponse[ComboResponse],
    summary="Get a combo owned by the caller's store",
)
async def get_combo(combo_id: UUID, service: ComboServiceDep, auth: StoreAuth) -> dict:
    combo = await service.get(auth, combo_id)
    return ok(await to_combo_response(service, combo))


@router.patch(
    "/{combo_id}",
    response_model=SuccessResponse[ComboResponse],
    summary="Update a combo owned by the caller's store",
)
async def update_combo(
    combo_id: UUID,
    payload: ComboUpdateRequest,
    service: ComboServiceDep,
    ip: ClientIp,
    auth: Annotated[StoreAuth, Depends(require_permission(Permission.PRODUCT_WRITE))],
) -> dict:
    combo = await service.update(auth, combo_id, payload, ip_address=ip)
    return ok(await to_combo_response(service, combo), message="Combo updated")


@router.delete(
    "/{combo_id}",
    response_model=SuccessResponse[None],
    summary="Soft-delete a combo",
)
async def delete_combo(
    combo_id: UUID,
    service: ComboServiceDep,
    ip: ClientIp,
    auth: Annotated[StoreAuth, Depends(require_permission(Permission.PRODUCT_WRITE))],
) -> dict:
    await service.soft_delete(auth, combo_id, ip_address=ip)
    return ok(None, message="Combo deleted")
