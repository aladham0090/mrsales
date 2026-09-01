"""In-store POS order endpoints (V1.0.0.4). Thin controllers only.

Prefix `/stores/me/pos-orders`, scoped to the caller's own store server-side.
Every route requires `pos_order:create` (cashier tier and up) AND a paid
subscription (`StoreFeature.POS_ORDERS`). Role is checked before tier.

`POST` rings up a sale: cash / wallet is completed immediately (receipt
number, stock decrement, cash-pool credit); a card order is left PENDING for
the stub card page.
"""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status

from app.core.entitlements import StoreFeature
from app.core.enums import PaymentMethod, PosOrderStatus
from app.core.permissions import Permission
from app.dependencies import (
    ClientIp,
    DbSession,
    StoreAuth,
    require_permission_and_paid_feature,
)
from app.schemas.common import ERROR_RESPONSES, PagedResult, SuccessResponse, ok
from app.schemas.pos_order import (
    DEMO_WALLET_NUMBER,
    PosCashSummaryResponse,
    PosOrderCreateRequest,
    PosOrderCreateResponse,
    PosOrderResponse,
    PosReceiptLine,
    PosReceiptResponse,
)
from app.services.pos_order_service import PosOrderService
from app.services.store_service import StoreService

router = APIRouter(
    prefix="/stores/me/pos-orders", tags=["pos-orders"], responses=ERROR_RESPONSES
)


def get_pos_service(session: DbSession) -> PosOrderService:
    return PosOrderService(session)


def get_store_service(session: DbSession) -> StoreService:
    return StoreService(session)


PosServiceDep = Annotated[PosOrderService, Depends(get_pos_service)]
StoreServiceDep = Annotated[StoreService, Depends(get_store_service)]

_PosAuth = Annotated[
    StoreAuth,
    Depends(
        require_permission_and_paid_feature(
            Permission.POS_ORDER_CREATE, StoreFeature.POS_ORDERS
        )
    ),
]

_WALLET_METHODS = {PaymentMethod.WALLET_INSTAPAY, PaymentMethod.WALLET_VODAFONE}


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    response_model=SuccessResponse[PosOrderCreateResponse],
    summary="Ring up an in-store sale",
    description=(
        "Cash / wallet orders complete immediately: a receipt number is "
        "allocated, stock is decremented, and the order total is credited to "
        "the store cash pool. A card order is created PENDING and the client "
        "routes to the card payment page."
    ),
)
async def create_pos_order(
    payload: PosOrderCreateRequest,
    service: PosServiceDep,
    ip: ClientIp,
    auth: _PosAuth,
) -> dict:
    order, low_stock = await service.create(auth, payload, ip_address=ip)
    pending_reason = (
        "card_payment" if order.status is PosOrderStatus.PENDING else None
    )
    wallet_number = (
        DEMO_WALLET_NUMBER if payload.payment_method in _WALLET_METHODS else None
    )
    return ok(
        PosOrderCreateResponse(
            order=PosOrderResponse.model_validate(order),
            low_stock=low_stock,
            pending_reason=pending_reason,
            wallet_number=wallet_number,
        ),
        message="Sale completed"
        if order.status is PosOrderStatus.COMPLETED
        else "Order created",
    )


@router.get(
    "",
    response_model=SuccessResponse[PagedResult[PosOrderResponse]],
    summary="List the caller's store POS orders",
)
async def list_pos_orders(
    service: PosServiceDep,
    auth: _PosAuth,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
    pos_status: PosOrderStatus | None = None,
) -> dict:
    rows, total = await service.list_for_store(
        auth, limit=limit, offset=offset, status=pos_status
    )
    return ok(
        PagedResult(
            items=[PosOrderResponse.model_validate(o) for o in rows],
            total=total,
            limit=limit,
            offset=offset,
        )
    )


@router.get(
    "/summary",
    response_model=SuccessResponse[PosCashSummaryResponse],
    summary="The store's cash pool balance and today's takings",
)
async def pos_cash_summary(
    service: PosServiceDep, store_service: StoreServiceDep, auth: _PosAuth
) -> dict:
    pool, count, taken = await service.cash_summary(auth)
    store = await store_service.get_own_store(auth)
    return ok(
        PosCashSummaryResponse(
            currency="EGP",
            pool_balance=pool,
            completed_orders_today=count,
            total_taken_today=taken,
        )
    )


@router.get(
    "/{pos_order_id}",
    response_model=SuccessResponse[PosOrderResponse],
    summary="Get one POS order owned by the caller's store",
)
async def get_pos_order(
    pos_order_id: UUID, service: PosServiceDep, auth: _PosAuth
) -> dict:
    order = await service.get(auth, pos_order_id)
    return ok(PosOrderResponse.model_validate(order))


@router.get(
    "/{pos_order_id}/receipt",
    response_model=SuccessResponse[PosReceiptResponse],
    summary="The structured receipt for a POS order",
)
async def get_pos_receipt(
    pos_order_id: UUID,
    service: PosServiceDep,
    store_service: StoreServiceDep,
    auth: _PosAuth,
) -> dict:
    order = await service.get(auth, pos_order_id)
    store = await store_service.get_own_store(auth)
    return ok(
        PosReceiptResponse(
            receipt_number=order.receipt_number,
            store_name=store.name,
            status=order.status,
            payment_method=order.payment_method,
            cashier_name=None,
            issued_at=order.completed_at,
            currency=order.currency,
            lines=[
                PosReceiptLine(
                    name=item.product_name_snapshot,
                    quantity=item.quantity,
                    unit_price=item.unit_price_snapshot,
                    discount=item.discount_snapshot,
                    line_total=item.line_total,
                )
                for item in order.items
            ],
            subtotal=order.subtotal,
            discount_total=order.discount_total,
            total=order.total,
        )
    )


@router.post(
    "/{pos_order_id}/void",
    response_model=SuccessResponse[PosOrderResponse],
    summary="Void a completed sale (reverses stock + cash pool)",
)
async def void_pos_order(
    pos_order_id: UUID,
    service: PosServiceDep,
    ip: ClientIp,
    auth: _PosAuth,
) -> dict:
    order = await service.void(auth, pos_order_id, ip_address=ip)
    return ok(PosOrderResponse.model_validate(order), message="Sale voided")
