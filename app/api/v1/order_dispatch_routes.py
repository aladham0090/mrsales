"""Delivery dispatch endpoints (V1.0.0.5). Thin controllers only.

Prefix `/stores/me/dispatches`, scoped to the caller's own store. Every route
requires `delivery_dispatch:handle` — held by the dedicated
`STORE_DELIVERY_AGENT` role and by managers/owners. No paid-tier gate:
delivery is core, like the existing delivery-settings routes.

A dispatch is created automatically by `OrderService` when a customer places
a delivery order; there is no create endpoint here.
"""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query

from app.core.permissions import Permission
from app.dependencies import (
    ClientIp,
    DbSession,
    StoreAuth,
    require_permission,
)
from app.schemas.common import ERROR_RESPONSES, SuccessResponse, ok
from app.schemas.order_dispatch import (
    DispatchAdvanceRequest,
    DispatchOrderSummary,
    DispatchWithOrderResponse,
    OrderDispatchResponse,
)
from app.services.order_dispatch_service import OrderDispatchService

router = APIRouter(
    prefix="/stores/me/dispatches",
    tags=["dispatches"],
    responses=ERROR_RESPONSES,
)


def get_dispatch_service(session: DbSession) -> OrderDispatchService:
    return OrderDispatchService(session)


DispatchServiceDep = Annotated[
    OrderDispatchService, Depends(get_dispatch_service)
]

_DispatchAuth = Annotated[
    StoreAuth,
    Depends(require_permission(Permission.DELIVERY_DISPATCH_HANDLE)),
]


def _with_order(dispatch) -> DispatchWithOrderResponse:
    order = dispatch.order
    return DispatchWithOrderResponse(
        dispatch=OrderDispatchResponse.model_validate(dispatch),
        order=DispatchOrderSummary(
            order_id=order.id,
            order_status=order.status,
            total=order.total,
            currency=order.currency,
            item_count=len(order.items),
            shipping_address=order.shipping_address,
        ),
    )


@router.get(
    "/queue",
    response_model=SuccessResponse[list[DispatchWithOrderResponse]],
    summary="The store's unclaimed / in-progress delivery queue",
)
async def dispatch_queue(
    service: DispatchServiceDep,
    auth: _DispatchAuth,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> dict:
    rows = await service.queue(auth, limit=limit, offset=offset)
    return ok([_with_order(d) for d in rows])


@router.get(
    "/mine",
    response_model=SuccessResponse[list[DispatchWithOrderResponse]],
    summary="Deliveries assigned to the calling delivery agent",
)
async def my_dispatches(
    service: DispatchServiceDep,
    auth: _DispatchAuth,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
    include_done: bool = False,
) -> dict:
    rows = await service.list_mine(
        auth, limit=limit, offset=offset, include_done=include_done
    )
    return ok([_with_order(d) for d in rows])


@router.get(
    "/{dispatch_id}",
    response_model=SuccessResponse[DispatchWithOrderResponse],
    summary="One dispatch owned by the caller's store",
)
async def get_dispatch(
    dispatch_id: UUID, service: DispatchServiceDep, auth: _DispatchAuth
) -> dict:
    return ok(_with_order(await service.get(auth, dispatch_id)))


@router.post(
    "/{dispatch_id}/claim",
    response_model=SuccessResponse[DispatchWithOrderResponse],
    summary="Claim a pending delivery",
)
async def claim_dispatch(
    dispatch_id: UUID,
    service: DispatchServiceDep,
    ip: ClientIp,
    auth: _DispatchAuth,
) -> dict:
    dispatch = await service.claim(auth, dispatch_id, ip_address=ip)
    return ok(_with_order(dispatch), message="Delivery claimed")


@router.post(
    "/{dispatch_id}/advance",
    response_model=SuccessResponse[DispatchWithOrderResponse],
    summary="Advance a delivery (picked up / delivered)",
)
async def advance_dispatch(
    dispatch_id: UUID,
    payload: DispatchAdvanceRequest,
    service: DispatchServiceDep,
    ip: ClientIp,
    auth: _DispatchAuth,
) -> dict:
    dispatch = await service.advance(
        auth, dispatch_id, payload.to_status, ip_address=ip
    )
    return ok(_with_order(dispatch), message="Delivery updated")
