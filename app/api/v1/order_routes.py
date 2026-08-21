"""Order endpoints (Sections 16, 32, 47, 48). Thin controllers only.

Two audiences, two prefixes: `/orders` (customer-facing, scoped by
`auth.customer_id`) and `/stores/me/orders` (store-facing, scoped by
`auth.store_id`). No route ever takes a customer id or accepts a client-
supplied price — money is always `PricingService`'s output, reached only
through `OrderService`.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query, status
from uuid import UUID

from app.core.enums import OrderStatus
from app.core.permissions import Permission
from app.dependencies import ClientIp, CustomerAuth, DbSession, StoreAuth, require_permission
from app.schemas.common import ERROR_RESPONSES, PagedResult, SuccessResponse, ok
from app.schemas.order import OrderCreateRequest, OrderResponse, OrderStatusUpdateRequest
from app.services.order_service import OrderService

router = APIRouter(tags=["orders"], responses=ERROR_RESPONSES)


def get_order_service(session: DbSession) -> OrderService:
    return OrderService(session)


OrderServiceDep = Annotated[OrderService, Depends(get_order_service)]


# --- customer-facing --------------------------------------------------------


@router.post(
    "/orders",
    status_code=status.HTTP_201_CREATED,
    response_model=SuccessResponse[OrderResponse],
    summary="Place an order",
    description=(
        "Every money figure is computed server-side by PricingService. "
        "Retried submissions with the same idempotency_key return the "
        "original order rather than creating a duplicate."
    ),
)
async def create_order(
    payload: OrderCreateRequest,
    service: OrderServiceDep,
    auth: CustomerAuth,
    ip: ClientIp,
) -> dict:
    order = await service.create_order(auth, payload, ip_address=ip)
    return ok(OrderResponse.model_validate(order), message="Order placed")


@router.get(
    "/orders",
    response_model=SuccessResponse[PagedResult[OrderResponse]],
    summary="List the caller's own orders",
)
async def list_own_orders(
    service: OrderServiceDep,
    auth: CustomerAuth,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> dict:
    rows, total = await service.list_for_customer(auth, limit=limit, offset=offset)
    return ok(
        PagedResult(
            items=[OrderResponse.model_validate(o) for o in rows],
            total=total,
            limit=limit,
            offset=offset,
        )
    )


@router.get(
    "/orders/{order_id}",
    response_model=SuccessResponse[OrderResponse],
    summary="Get one of the caller's own orders",
)
async def get_own_order(
    order_id: UUID, service: OrderServiceDep, auth: CustomerAuth
) -> dict:
    order = await service.get_for_customer(auth, order_id)
    return ok(OrderResponse.model_validate(order))


@router.post(
    "/orders/{order_id}/cancel",
    response_model=SuccessResponse[OrderResponse],
    summary="Cancel the caller's own order, while still cancellable",
)
async def cancel_own_order(
    order_id: UUID, service: OrderServiceDep, auth: CustomerAuth, ip: ClientIp
) -> dict:
    order = await service.cancel_own_order(auth, order_id, ip_address=ip)
    return ok(OrderResponse.model_validate(order), message="Order cancelled")


# --- store-facing ------------------------------------------------------


@router.get(
    "/stores/me/orders",
    response_model=SuccessResponse[PagedResult[OrderResponse]],
    summary="List the caller's store orders",
)
async def list_store_orders(
    service: OrderServiceDep,
    auth: Annotated[StoreAuth, Depends(require_permission(Permission.ORDER_READ))],
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
    order_status: OrderStatus | None = None,
) -> dict:
    rows, total = await service.list_for_store(
        auth, limit=limit, offset=offset, status=order_status
    )
    return ok(
        PagedResult(
            items=[OrderResponse.model_validate(o) for o in rows],
            total=total,
            limit=limit,
            offset=offset,
        )
    )


@router.get(
    "/stores/me/orders/{order_id}",
    response_model=SuccessResponse[OrderResponse],
    summary="Get an order owned by the caller's store",
)
async def get_store_order(
    order_id: UUID,
    service: OrderServiceDep,
    auth: Annotated[StoreAuth, Depends(require_permission(Permission.ORDER_READ))],
) -> dict:
    order = await service.get_for_store(auth, order_id)
    return ok(OrderResponse.model_validate(order))


@router.patch(
    "/stores/me/orders/{order_id}/status",
    response_model=SuccessResponse[OrderResponse],
    summary="Update an order's status (Section 10 state machine enforced)",
)
async def update_order_status(
    order_id: UUID,
    payload: OrderStatusUpdateRequest,
    service: OrderServiceDep,
    ip: ClientIp,
    auth: Annotated[
        StoreAuth, Depends(require_permission(Permission.ORDER_UPDATE_STATUS))
    ],
) -> dict:
    order = await service.update_status_as_store(
        auth, order_id, payload.status, ip_address=ip
    )
    return ok(OrderResponse.model_validate(order), message="Order status updated")
