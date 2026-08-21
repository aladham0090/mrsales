"""Discount endpoints (Section 12). Thin controllers only.

The negotiation-ladder endpoint is deliberately store/customer agnostic on
authorization: it is meant to be called by the AI gateway's tool layer with a
server-side session context, not directly negotiated by a raw client request.
It is exposed here for completeness/testing behind store auth in the caller's
own store; the AI tool path calls `DiscountService` directly (Section 24).
"""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status

from app.core.permissions import Permission
from app.dependencies import ClientIp, DbSession, StoreAuth, require_permission
from app.schemas.common import ERROR_RESPONSES, PagedResult, SuccessResponse, ok
from app.schemas.discount import (
    DiscountCreateRequest,
    DiscountResponse,
    DiscountUpdateRequest,
    PublicDiscountResponse,
)
from app.services.discount_service import DiscountService

router = APIRouter(prefix="/discounts", tags=["discounts"], responses=ERROR_RESPONSES)


def get_discount_service(session: DbSession) -> DiscountService:
    return DiscountService(session)


DiscountServiceDep = Annotated[DiscountService, Depends(get_discount_service)]


# --- public / customer read path --------------------------------------------


@router.get(
    "/public",
    response_model=SuccessResponse[list[PublicDiscountResponse]],
    summary="List active discounts for a store",
)
async def list_public_discounts(
    service: DiscountServiceDep,
    store_id: UUID,
    product_id: UUID | None = None,
) -> dict:
    discounts = await service.list_active_for_customer(
        store_id, product_id=product_id
    )
    return ok([PublicDiscountResponse.model_validate(d) for d in discounts])


# --- store-side CRUD ----------------------------------------------------


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    response_model=SuccessResponse[DiscountResponse],
    summary="Create a discount in the caller's store",
)
async def create_discount(
    payload: DiscountCreateRequest,
    service: DiscountServiceDep,
    ip: ClientIp,
    auth: Annotated[
        StoreAuth, Depends(require_permission(Permission.DISCOUNT_WRITE))
    ],
) -> dict:
    discount = await service.create(auth, payload, ip_address=ip)
    return ok(DiscountResponse.model_validate(discount), message="Discount created")


@router.get(
    "",
    response_model=SuccessResponse[PagedResult[DiscountResponse]],
    summary="List the caller's store discounts",
)
async def list_discounts(
    service: DiscountServiceDep,
    auth: StoreAuth,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
    include_inactive: bool = True,
) -> dict:
    rows, total = await service.list_for_store(
        auth, limit=limit, offset=offset, include_inactive=include_inactive
    )
    return ok(
        PagedResult(
            items=[DiscountResponse.model_validate(d) for d in rows],
            total=total,
            limit=limit,
            offset=offset,
        )
    )


@router.get(
    "/{discount_id}",
    response_model=SuccessResponse[DiscountResponse],
    summary="Get a discount owned by the caller's store",
)
async def get_discount(
    discount_id: UUID, service: DiscountServiceDep, auth: StoreAuth
) -> dict:
    discount = await service.get(auth, discount_id)
    return ok(DiscountResponse.model_validate(discount))


@router.patch(
    "/{discount_id}",
    response_model=SuccessResponse[DiscountResponse],
    summary="Update a discount owned by the caller's store",
)
async def update_discount(
    discount_id: UUID,
    payload: DiscountUpdateRequest,
    service: DiscountServiceDep,
    ip: ClientIp,
    auth: Annotated[
        StoreAuth, Depends(require_permission(Permission.DISCOUNT_WRITE))
    ],
) -> dict:
    discount = await service.update(auth, discount_id, payload, ip_address=ip)
    return ok(DiscountResponse.model_validate(discount), message="Discount updated")


@router.post(
    "/{discount_id}/deactivate",
    response_model=SuccessResponse[DiscountResponse],
    summary="Deactivate a discount (Section 1.13 — never hard-deleted)",
)
async def deactivate_discount(
    discount_id: UUID,
    service: DiscountServiceDep,
    ip: ClientIp,
    auth: Annotated[
        StoreAuth, Depends(require_permission(Permission.DISCOUNT_WRITE))
    ],
) -> dict:
    discount = await service.deactivate(auth, discount_id, ip_address=ip)
    return ok(
        DiscountResponse.model_validate(discount), message="Discount deactivated"
    )
