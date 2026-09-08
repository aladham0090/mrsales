"""Category endpoints (V1.0.0.7). Thin controllers only.

Writes are gated by `product:write` (the same tier as editing a product);
reads only need a store-user session. `store_id` is always taken from the
token, never a path or body.
"""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status

from app.core.permissions import Permission
from app.dependencies import ClientIp, DbSession, StoreAuth, require_permission
from app.schemas.category import (
    CategoryCreateRequest,
    CategoryResponse,
    CategoryUpdateRequest,
)
from app.schemas.common import ERROR_RESPONSES, PagedResult, SuccessResponse, ok
from app.services.category_service import CategoryService

router = APIRouter(
    prefix="/categories", tags=["categories"], responses=ERROR_RESPONSES
)


def get_category_service(session: DbSession) -> CategoryService:
    return CategoryService(session)


CategoryServiceDep = Annotated[CategoryService, Depends(get_category_service)]


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    response_model=SuccessResponse[CategoryResponse],
    summary="Create a category in the caller's store",
)
async def create_category(
    payload: CategoryCreateRequest,
    service: CategoryServiceDep,
    ip: ClientIp,
    auth: Annotated[
        StoreAuth, Depends(require_permission(Permission.PRODUCT_WRITE))
    ],
) -> dict:
    category = await service.create(auth, payload, ip_address=ip)
    return ok(
        CategoryResponse.model_validate(category), message="Category created"
    )


@router.get(
    "",
    response_model=SuccessResponse[PagedResult[CategoryResponse]],
    summary="List the caller's store categories",
)
async def list_categories(
    service: CategoryServiceDep,
    auth: StoreAuth,
    limit: Annotated[int, Query(ge=1, le=200)] = 100,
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
            items=[CategoryResponse.model_validate(c) for c in rows],
            total=total,
            limit=limit,
            offset=offset,
        )
    )


@router.get(
    "/{category_id}",
    response_model=SuccessResponse[CategoryResponse],
    summary="Get a category owned by the caller's store",
)
async def get_category(
    category_id: UUID, service: CategoryServiceDep, auth: StoreAuth
) -> dict:
    category = await service.get(auth, category_id)
    return ok(CategoryResponse.model_validate(category))


@router.patch(
    "/{category_id}",
    response_model=SuccessResponse[CategoryResponse],
    summary="Update a category owned by the caller's store",
)
async def update_category(
    category_id: UUID,
    payload: CategoryUpdateRequest,
    service: CategoryServiceDep,
    ip: ClientIp,
    auth: Annotated[
        StoreAuth, Depends(require_permission(Permission.PRODUCT_WRITE))
    ],
) -> dict:
    category = await service.update(auth, category_id, payload, ip_address=ip)
    return ok(
        CategoryResponse.model_validate(category), message="Category updated"
    )


@router.delete(
    "/{category_id}",
    response_model=SuccessResponse[None],
    summary="Soft-delete a category; its products become uncategorised",
)
async def delete_category(
    category_id: UUID,
    service: CategoryServiceDep,
    ip: ClientIp,
    auth: Annotated[
        StoreAuth, Depends(require_permission(Permission.PRODUCT_WRITE))
    ],
) -> dict:
    await service.soft_delete(auth, category_id, ip_address=ip)
    return ok(None, message="Category deleted")
