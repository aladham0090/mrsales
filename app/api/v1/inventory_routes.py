"""Inventory endpoints. Thin controllers only.

Manual stock corrections sit at the `inventory:adjust` tier (the same tier as
`product:write`); reading the movement ledger only needs `purchase_order:read`,
which the employee tier holds.
"""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query

from app.core.permissions import Permission
from app.dependencies import ClientIp, DbSession, StoreAuth, require_permission
from app.schemas.common import ERROR_RESPONSES, PagedResult, SuccessResponse, ok
from app.schemas.inventory import StockAdjustmentRequest, StockMovementResponse
from app.schemas.product import ProductResponse
from app.services.inventory_service import InventoryService

router = APIRouter(prefix="/inventory", tags=["inventory"], responses=ERROR_RESPONSES)


def get_inventory_service(session: DbSession) -> InventoryService:
    return InventoryService(session)


InventoryServiceDep = Annotated[InventoryService, Depends(get_inventory_service)]


@router.post(
    "/products/{product_id}/adjust",
    response_model=SuccessResponse[ProductResponse],
    summary="Correct a product's stock quantity",
    description=(
        "Absolute correction (stock take, damage, shrinkage). Writes a "
        "MANUAL_ADJUSTMENT row to the stock movement ledger."
    ),
)
async def adjust_stock(
    product_id: UUID,
    payload: StockAdjustmentRequest,
    service: InventoryServiceDep,
    ip: ClientIp,
    auth: Annotated[
        StoreAuth, Depends(require_permission(Permission.INVENTORY_ADJUST))
    ],
) -> dict:
    product = await service.manual_adjustment(
        auth,
        product_id,
        payload.new_quantity,
        reason_note=payload.reason_note,
        ip_address=ip,
    )
    return ok(ProductResponse.model_validate(product), message="Stock adjusted")


@router.get(
    "/movements",
    response_model=SuccessResponse[PagedResult[StockMovementResponse]],
    summary="Stock movement ledger for the caller's store",
)
async def list_stock_movements(
    service: InventoryServiceDep,
    auth: Annotated[
        StoreAuth, Depends(require_permission(Permission.PURCHASE_ORDER_READ))
    ],
    product_id: UUID | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> dict:
    rows, total = await service.list_movements(
        auth, product_id=product_id, limit=limit, offset=offset
    )
    return ok(
        PagedResult(
            items=[StockMovementResponse.model_validate(row) for row in rows],
            total=total,
            limit=limit,
            offset=offset,
        )
    )
