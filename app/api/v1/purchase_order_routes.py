"""Purchase order endpoints. Thin controllers only.

Every write is gated by `purchase_order:manage` (OWNER + PLATFORM_ADMIN only):
purchasing commits real money, so it sits above the product:write tier.
Reads use `purchase_order:read`, which reaches the employee tier.
"""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile, status

from app.core.enums import PurchaseOrderPaymentStatus, PurchaseOrderStatus
from app.core.permissions import Permission
from app.dependencies import ClientIp, DbSession, StoreAuth, require_permission
from app.schemas.common import ERROR_RESPONSES, PagedResult, SuccessResponse, ok
from app.schemas.purchase_order import (
    PurchaseOrderCreateRequest,
    PurchaseOrderDetailResponse,
    PurchaseOrderPaymentRequest,
    PurchaseOrderPaymentResponse,
    PurchaseOrderReceiveRequest,
    PurchaseOrderResponse,
)
from app.services.bulk_import_service import BulkImportService
from app.services.purchase_order_service import PurchaseOrderService

router = APIRouter(
    prefix="/purchase-orders", tags=["purchase-orders"], responses=ERROR_RESPONSES
)


def get_purchase_order_service(session: DbSession) -> PurchaseOrderService:
    return PurchaseOrderService(session)


def get_bulk_import_service(session: DbSession) -> BulkImportService:
    return BulkImportService(session)


PurchaseOrderServiceDep = Annotated[
    PurchaseOrderService, Depends(get_purchase_order_service)
]
BulkImportServiceDep = Annotated[
    BulkImportService, Depends(get_bulk_import_service)
]


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    response_model=SuccessResponse[PurchaseOrderDetailResponse],
    summary="Create a draft purchase order",
    description=(
        "Line costs come from `product_suppliers` unless overridden per line; "
        "every total is recomputed server-side and never taken from the client."
    ),
)
async def create_purchase_order(
    payload: PurchaseOrderCreateRequest,
    service: PurchaseOrderServiceDep,
    ip: ClientIp,
    auth: Annotated[
        StoreAuth, Depends(require_permission(Permission.PURCHASE_ORDER_MANAGE))
    ],
) -> dict:
    purchase_order = await service.create_draft(auth, payload, ip_address=ip)
    return ok(
        PurchaseOrderDetailResponse.model_validate(purchase_order),
        message="Purchase order created",
    )


@router.post(
    "/import",
    status_code=status.HTTP_201_CREATED,
    response_model=SuccessResponse[PurchaseOrderDetailResponse],
    summary="Create one draft purchase order from a .csv or .xlsx of line items",
    description=(
        "Send `supplier_id` as a form field alongside the file; the file "
        "supplies the line items. Required column: quantity. Each row must "
        "also identify its product by one of `product_id`, `sku`, or "
        "`product_name`, and may carry an optional `unit_cost` override — "
        "without one, the cost on file for that product/supplier pairing is "
        "used. The header is row 1, so data starts at row 2.\n\n"
        "**All-or-nothing:** every row is validated before the purchase order "
        "is created. If any row fails, no purchase order is created and the "
        "response is a 422 VALIDATION_ERROR whose `details.rows` lists each "
        "bad row by its spreadsheet row number."
    ),
)
async def import_purchase_order(
    service: BulkImportServiceDep,
    ip: ClientIp,
    auth: Annotated[
        StoreAuth, Depends(require_permission(Permission.PURCHASE_ORDER_MANAGE))
    ],
    supplier_id: Annotated[UUID, Form(description="Supplier to order from")],
    file: Annotated[UploadFile, File(description="A .csv or .xlsx file")],
) -> dict:
    payload = await file.read()
    purchase_order = await service.import_purchase_order(
        auth,
        supplier_id=supplier_id,
        filename=file.filename,
        content_type=file.content_type,
        payload=payload,
        ip_address=ip,
    )
    return ok(
        PurchaseOrderDetailResponse.model_validate(purchase_order),
        message=f"Purchase order created with {len(purchase_order.items)} line(s)",
    )


@router.get(
    "",
    response_model=SuccessResponse[PagedResult[PurchaseOrderResponse]],
    summary="List the caller's store purchase orders",
)
async def list_purchase_orders(
    service: PurchaseOrderServiceDep,
    auth: Annotated[
        StoreAuth, Depends(require_permission(Permission.PURCHASE_ORDER_READ))
    ],
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
    po_status: PurchaseOrderStatus | None = None,
    payment_status: PurchaseOrderPaymentStatus | None = None,
    supplier_id: UUID | None = None,
) -> dict:
    rows, total = await service.list_for_store(
        auth,
        limit=limit,
        offset=offset,
        status=po_status,
        payment_status=payment_status,
        supplier_id=supplier_id,
    )
    return ok(
        PagedResult(
            items=[PurchaseOrderResponse.model_validate(row) for row in rows],
            total=total,
            limit=limit,
            offset=offset,
        )
    )


@router.get(
    "/{purchase_order_id}",
    response_model=SuccessResponse[PurchaseOrderDetailResponse],
    summary="Get a purchase order owned by the caller's store",
)
async def get_purchase_order(
    purchase_order_id: UUID,
    service: PurchaseOrderServiceDep,
    auth: Annotated[
        StoreAuth, Depends(require_permission(Permission.PURCHASE_ORDER_READ))
    ],
) -> dict:
    purchase_order = await service.get(auth, purchase_order_id)
    return ok(PurchaseOrderDetailResponse.model_validate(purchase_order))


@router.post(
    "/{purchase_order_id}/send",
    response_model=SuccessResponse[PurchaseOrderDetailResponse],
    summary="Send a draft purchase order to its supplier",
)
async def send_purchase_order(
    purchase_order_id: UUID,
    service: PurchaseOrderServiceDep,
    ip: ClientIp,
    auth: Annotated[
        StoreAuth, Depends(require_permission(Permission.PURCHASE_ORDER_MANAGE))
    ],
) -> dict:
    purchase_order = await service.send(auth, purchase_order_id, ip_address=ip)
    return ok(
        PurchaseOrderDetailResponse.model_validate(purchase_order),
        message="Purchase order sent",
    )


@router.post(
    "/{purchase_order_id}/receive",
    response_model=SuccessResponse[PurchaseOrderDetailResponse],
    summary="Record a delivery against a purchase order",
    description=(
        "Updates received quantities, increments stock, and writes one stock "
        "movement per line — all in one transaction."
    ),
)
async def receive_purchase_order(
    purchase_order_id: UUID,
    payload: PurchaseOrderReceiveRequest,
    service: PurchaseOrderServiceDep,
    ip: ClientIp,
    auth: Annotated[
        StoreAuth, Depends(require_permission(Permission.PURCHASE_ORDER_MANAGE))
    ],
) -> dict:
    purchase_order = await service.receive(
        auth, purchase_order_id, payload, ip_address=ip
    )
    return ok(
        PurchaseOrderDetailResponse.model_validate(purchase_order),
        message="Delivery recorded",
    )


@router.post(
    "/{purchase_order_id}/payments",
    status_code=status.HTTP_201_CREATED,
    response_model=SuccessResponse[PurchaseOrderDetailResponse],
    summary="Record a payment against a purchase order",
)
async def record_purchase_order_payment(
    purchase_order_id: UUID,
    payload: PurchaseOrderPaymentRequest,
    service: PurchaseOrderServiceDep,
    ip: ClientIp,
    auth: Annotated[
        StoreAuth, Depends(require_permission(Permission.PURCHASE_ORDER_MANAGE))
    ],
) -> dict:
    purchase_order = await service.record_payment(
        auth,
        purchase_order_id,
        payload.amount,
        method=payload.method,
        notes=payload.notes,
        ip_address=ip,
    )
    return ok(
        PurchaseOrderDetailResponse.model_validate(purchase_order),
        message="Payment recorded",
    )


@router.get(
    "/{purchase_order_id}/payments",
    response_model=SuccessResponse[list[PurchaseOrderPaymentResponse]],
    summary="List the payment ledger for a purchase order",
)
async def list_purchase_order_payments(
    purchase_order_id: UUID,
    service: PurchaseOrderServiceDep,
    auth: Annotated[
        StoreAuth, Depends(require_permission(Permission.PURCHASE_ORDER_READ))
    ],
) -> dict:
    payments = await service.list_payments(auth, purchase_order_id)
    return ok([PurchaseOrderPaymentResponse.model_validate(p) for p in payments])


@router.post(
    "/{purchase_order_id}/cancel",
    response_model=SuccessResponse[PurchaseOrderDetailResponse],
    summary="Cancel a draft or sent purchase order",
)
async def cancel_purchase_order(
    purchase_order_id: UUID,
    service: PurchaseOrderServiceDep,
    ip: ClientIp,
    auth: Annotated[
        StoreAuth, Depends(require_permission(Permission.PURCHASE_ORDER_MANAGE))
    ],
) -> dict:
    purchase_order = await service.cancel(auth, purchase_order_id, ip_address=ip)
    return ok(
        PurchaseOrderDetailResponse.model_validate(purchase_order),
        message="Purchase order cancelled",
    )
