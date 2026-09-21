"""Item endpoints (Items/Batches/Combos round). Thin controllers only.

Writes are gated by `product:write` (same tier as editing a product/category
— Items are backroom catalog configuration). `store_id` is always taken from
the token.
"""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status

from app.core.permissions import Permission
from app.dependencies import ClientIp, DbSession, StoreAuth, require_permission
from app.schemas.common import ERROR_RESPONSES, PagedResult, SuccessResponse, ok
from app.schemas.item import ItemCreateRequest, ItemResponse, ItemUpdateRequest
from app.services.item_service import ItemService

router = APIRouter(prefix="/items", tags=["items"], responses=ERROR_RESPONSES)


def get_item_service(session: DbSession) -> ItemService:
    return ItemService(session)


ItemServiceDep = Annotated[ItemService, Depends(get_item_service)]


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    response_model=SuccessResponse[ItemResponse],
    summary="Create an item in the caller's store",
)
async def create_item(
    payload: ItemCreateRequest,
    service: ItemServiceDep,
    ip: ClientIp,
    auth: Annotated[StoreAuth, Depends(require_permission(Permission.PRODUCT_WRITE))],
) -> dict:
    item = await service.create(auth, payload, ip_address=ip)
    return ok(ItemResponse.model_validate(item), message="Item created")


@router.get(
    "",
    response_model=SuccessResponse[PagedResult[ItemResponse]],
    summary="List the caller's store items",
)
async def list_items(
    service: ItemServiceDep,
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
            items=[ItemResponse.model_validate(i) for i in rows],
            total=total,
            limit=limit,
            offset=offset,
        )
    )


@router.get(
    "/{item_id}",
    response_model=SuccessResponse[ItemResponse],
    summary="Get an item owned by the caller's store",
)
async def get_item(item_id: UUID, service: ItemServiceDep, auth: StoreAuth) -> dict:
    item = await service.get(auth, item_id)
    return ok(ItemResponse.model_validate(item))


@router.patch(
    "/{item_id}",
    response_model=SuccessResponse[ItemResponse],
    summary="Update an item owned by the caller's store",
)
async def update_item(
    item_id: UUID,
    payload: ItemUpdateRequest,
    service: ItemServiceDep,
    ip: ClientIp,
    auth: Annotated[StoreAuth, Depends(require_permission(Permission.PRODUCT_WRITE))],
) -> dict:
    item = await service.update(auth, item_id, payload, ip_address=ip)
    return ok(ItemResponse.model_validate(item), message="Item updated")


@router.delete(
    "/{item_id}",
    response_model=SuccessResponse[None],
    summary="Soft-delete an item",
)
async def delete_item(
    item_id: UUID,
    service: ItemServiceDep,
    ip: ClientIp,
    auth: Annotated[StoreAuth, Depends(require_permission(Permission.PRODUCT_WRITE))],
) -> dict:
    await service.soft_delete(auth, item_id, ip_address=ip)
    return ok(None, message="Item deleted")
