"""Supplier endpoints. Thin controllers only.

Writes are gated by `store:manage` (OWNER + PLATFORM_ADMIN): a supplier is
store configuration and commits no money on its own. Reads only require a
store-user session, matching the product read tier.
"""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status

from app.core.permissions import Permission
from app.dependencies import ClientIp, DbSession, StoreAuth, require_permission
from app.schemas.common import ERROR_RESPONSES, PagedResult, SuccessResponse, ok
from app.schemas.supplier import (
    ProductSupplierLinkRequest,
    ProductSupplierResponse,
    SupplierCreateRequest,
    SupplierResponse,
    SupplierUpdateRequest,
)
from app.services.supplier_service import SupplierService

router = APIRouter(prefix="/suppliers", tags=["suppliers"], responses=ERROR_RESPONSES)


def get_supplier_service(session: DbSession) -> SupplierService:
    return SupplierService(session)


SupplierServiceDep = Annotated[SupplierService, Depends(get_supplier_service)]


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    response_model=SuccessResponse[SupplierResponse],
    summary="Create a supplier in the caller's store",
)
async def create_supplier(
    payload: SupplierCreateRequest,
    service: SupplierServiceDep,
    ip: ClientIp,
    auth: Annotated[StoreAuth, Depends(require_permission(Permission.STORE_MANAGE))],
) -> dict:
    supplier = await service.create(auth, payload, ip_address=ip)
    return ok(SupplierResponse.model_validate(supplier), message="Supplier created")


@router.get(
    "",
    response_model=SuccessResponse[PagedResult[SupplierResponse]],
    summary="List the caller's store suppliers",
)
async def list_suppliers(
    service: SupplierServiceDep,
    auth: StoreAuth,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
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
            items=[SupplierResponse.model_validate(s) for s in rows],
            total=total,
            limit=limit,
            offset=offset,
        )
    )


@router.get(
    "/{supplier_id}",
    response_model=SuccessResponse[SupplierResponse],
    summary="Get a supplier owned by the caller's store",
)
async def get_supplier(
    supplier_id: UUID, service: SupplierServiceDep, auth: StoreAuth
) -> dict:
    supplier = await service.get(auth, supplier_id)
    return ok(SupplierResponse.model_validate(supplier))


@router.patch(
    "/{supplier_id}",
    response_model=SuccessResponse[SupplierResponse],
    summary="Update a supplier owned by the caller's store",
)
async def update_supplier(
    supplier_id: UUID,
    payload: SupplierUpdateRequest,
    service: SupplierServiceDep,
    ip: ClientIp,
    auth: Annotated[StoreAuth, Depends(require_permission(Permission.STORE_MANAGE))],
) -> dict:
    supplier = await service.update(auth, supplier_id, payload, ip_address=ip)
    return ok(SupplierResponse.model_validate(supplier), message="Supplier updated")


@router.post(
    "/{supplier_id}/deactivate",
    response_model=SuccessResponse[SupplierResponse],
    summary="Deactivate a supplier (never hard-deleted)",
)
async def deactivate_supplier(
    supplier_id: UUID,
    service: SupplierServiceDep,
    ip: ClientIp,
    auth: Annotated[StoreAuth, Depends(require_permission(Permission.STORE_MANAGE))],
) -> dict:
    supplier = await service.deactivate(auth, supplier_id, ip_address=ip)
    return ok(
        SupplierResponse.model_validate(supplier), message="Supplier deactivated"
    )


@router.get(
    "/{supplier_id}/products",
    response_model=SuccessResponse[list[ProductSupplierResponse]],
    summary="List the products linked to a supplier",
)
async def list_supplier_products(
    supplier_id: UUID, service: SupplierServiceDep, auth: StoreAuth
) -> dict:
    links = await service.list_supplier_products(auth, supplier_id)
    return ok([ProductSupplierResponse.model_validate(link) for link in links])


@router.post(
    "/{supplier_id}/products",
    status_code=status.HTTP_201_CREATED,
    response_model=SuccessResponse[ProductSupplierResponse],
    summary="Link a product to a supplier at a cost price",
)
async def link_supplier_product(
    supplier_id: UUID,
    payload: ProductSupplierLinkRequest,
    service: SupplierServiceDep,
    ip: ClientIp,
    auth: Annotated[StoreAuth, Depends(require_permission(Permission.STORE_MANAGE))],
) -> dict:
    link = await service.link_product(auth, supplier_id, payload, ip_address=ip)
    return ok(ProductSupplierResponse.model_validate(link), message="Product linked")


@router.delete(
    "/{supplier_id}/products/{product_id}",
    response_model=SuccessResponse[None],
    summary="Unlink a product from a supplier",
)
async def unlink_supplier_product(
    supplier_id: UUID,
    product_id: UUID,
    service: SupplierServiceDep,
    ip: ClientIp,
    auth: Annotated[StoreAuth, Depends(require_permission(Permission.STORE_MANAGE))],
) -> dict:
    await service.unlink_product(auth, supplier_id, product_id, ip_address=ip)
    return ok(None, message="Product unlinked")
