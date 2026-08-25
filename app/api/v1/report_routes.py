"""Reporting endpoints (Section 50). Thin controllers only."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response

from app.core.enums import OrderStatus
from app.core.permissions import Permission
from app.core.security import AuthContext
from app.dependencies import (
    DbSession,
    StoreAuth,
    require_permission,
    require_permission_allow_query_token,
)
from app.schemas.common import ERROR_RESPONSES, SuccessResponse, ok
from app.schemas.inventory_report import (
    InventoryDashboardResponse,
    ProductUnitsSoldResponse,
    StockMovementHistoryResponse,
    SupplierSpendResponse,
)
from app.schemas.report import RevenueTimeseriesResponse, SalesDashboardResponse
from app.services.inventory_report_service import InventoryReportService
from app.services.report_service import ReportService
from app.services.supplier_report_service import SupplierReportService

router = APIRouter(prefix="/reports", tags=["reports"], responses=ERROR_RESPONSES)


def get_report_service(session: DbSession) -> ReportService:
    return ReportService(session)


def get_inventory_report_service(session: DbSession) -> InventoryReportService:
    return InventoryReportService(session)


def get_supplier_report_service(session: DbSession) -> SupplierReportService:
    return SupplierReportService(session)


ReportServiceDep = Annotated[ReportService, Depends(get_report_service)]
InventoryReportServiceDep = Annotated[
    InventoryReportService, Depends(get_inventory_report_service)
]
SupplierReportServiceDep = Annotated[
    SupplierReportService, Depends(get_supplier_report_service)
]


@router.get(
    "/sales",
    response_model=SuccessResponse[SalesDashboardResponse],
    summary="Sales dashboard for the caller's store",
    description=(
        "Deterministic SQL aggregates: order counts, revenue, status "
        "breakdown, top products, and distinct customers over an optional "
        "date window. Revenue figures exclude cancelled/failed orders."
    ),
)
async def sales_dashboard(
    service: ReportServiceDep,
    auth: Annotated[StoreAuth, Depends(require_permission(Permission.REPORT_READ))],
    start: datetime | None = None,
    end: datetime | None = None,
) -> dict:
    dashboard = await service.sales_dashboard(auth, start=start, end=end)
    return ok(dashboard)


@router.get(
    "/sales/timeseries",
    response_model=SuccessResponse[RevenueTimeseriesResponse],
    summary="Daily revenue series for the caller's store",
    description=(
        "One point per calendar day (UTC), gap-filled with zeroes so a "
        "chart never has to guess. Defaults to the trailing 30 days when no "
        "window is given. Revenue figures exclude cancelled/failed orders."
    ),
)
async def sales_timeseries(
    service: ReportServiceDep,
    auth: Annotated[StoreAuth, Depends(require_permission(Permission.REPORT_READ))],
    start: datetime | None = None,
    end: datetime | None = None,
) -> dict:
    series = await service.revenue_timeseries(auth, start=start, end=end)
    return ok(series)


@router.get(
    "/inventory",
    response_model=SuccessResponse[InventoryDashboardResponse],
    summary="Inventory dashboard for the caller's store",
    description=(
        "Deterministic SQL aggregates: tracked product count, total units, "
        "out-of-stock/low-stock/reorder counts, stock value at supplier cost, "
        "and the products currently needing attention."
    ),
)
async def inventory_dashboard(
    service: InventoryReportServiceDep,
    auth: Annotated[StoreAuth, Depends(require_permission(Permission.REPORT_READ))],
) -> dict:
    dashboard = await service.dashboard(auth)
    return ok(dashboard)


@router.get(
    "/inventory/products/{product_id}/units-sold",
    response_model=SuccessResponse[ProductUnitsSoldResponse],
    summary="Units sold for one product over an optional window",
)
async def product_units_sold(
    product_id: UUID,
    service: InventoryReportServiceDep,
    auth: Annotated[StoreAuth, Depends(require_permission(Permission.REPORT_READ))],
    start: datetime | None = None,
    end: datetime | None = None,
) -> dict:
    result = await service.units_sold_for_product(
        auth, product_id, start=start, end=end
    )
    return ok(result)


@router.get(
    "/stock-movements/{product_id}",
    response_model=SuccessResponse[StockMovementHistoryResponse],
    summary="Stock movement history for one product",
    description=(
        "The ledger behind a product's current quantity: net movement per "
        "reason plus the individual movements."
    ),
)
async def stock_movement_history(
    product_id: UUID,
    service: InventoryReportServiceDep,
    auth: Annotated[StoreAuth, Depends(require_permission(Permission.REPORT_READ))],
    start: datetime | None = None,
    end: datetime | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> dict:
    history = await service.movement_history(
        auth, product_id, start=start, end=end, limit=limit, offset=offset
    )
    return ok(history)


@router.get(
    "/suppliers",
    response_model=SuccessResponse[SupplierSpendResponse],
    summary="Supplier spend and outstanding balances",
    description=(
        "Spend per supplier over an optional window plus every purchase order "
        "still owing money, soonest due date first. Cancelled purchase orders "
        "are excluded — they never represented real spend."
    ),
)
async def supplier_spend(
    service: SupplierReportServiceDep,
    auth: Annotated[StoreAuth, Depends(require_permission(Permission.REPORT_READ))],
    supplier_id: UUID | None = None,
    start: datetime | None = None,
    end: datetime | None = None,
) -> dict:
    summary = await service.spend_summary(
        auth, supplier_id=supplier_id, start=start, end=end
    )
    return ok(summary)


@router.get(
    "/export/orders.csv",
    summary="Export the caller's store orders as CSV",
    description=(
        "One row per order line item, for the caller's store, over an "
        "optional date window and status filter. Accepts the access token "
        "via `?access_token=` as well as the Authorization header, since "
        "this route is meant to be opened as a plain browser navigation."
    ),
)
async def export_orders_csv(
    service: ReportServiceDep,
    auth: Annotated[
        AuthContext,
        Depends(require_permission_allow_query_token(Permission.REPORT_READ)),
    ],
    start: datetime | None = None,
    end: datetime | None = None,
    order_status: OrderStatus | None = None,
) -> Response:
    csv_text = await service.export_orders_csv(
        auth, start=start, end=end, status=order_status
    )
    return Response(
        content=csv_text,
        media_type="text/csv",
        headers={
            "Content-Disposition": 'attachment; filename="orders.csv"',
        },
    )


@router.get(
    "/export/inventory.csv",
    summary="Export the caller's store inventory as CSV",
    description=(
        "Current stock for every product in the caller's store. Accepts the "
        "access token via `?access_token=` as well as the Authorization "
        "header, since this route is opened as a plain browser navigation."
    ),
)
async def export_inventory_csv(
    service: InventoryReportServiceDep,
    auth: Annotated[
        AuthContext,
        Depends(require_permission_allow_query_token(Permission.REPORT_READ)),
    ],
) -> Response:
    csv_text = await service.export_inventory_csv(auth)
    return Response(
        content=csv_text,
        media_type="text/csv",
        headers={
            "Content-Disposition": 'attachment; filename="inventory.csv"',
        },
    )


@router.get(
    "/export/purchase-orders.csv",
    summary="Export the caller's store purchase orders as CSV",
    description=(
        "One row per purchase order line, over an optional date window. "
        "Accepts the access token via `?access_token=` as well as the "
        "Authorization header, for plain browser navigation."
    ),
)
async def export_purchase_orders_csv(
    service: SupplierReportServiceDep,
    auth: Annotated[
        AuthContext,
        Depends(require_permission_allow_query_token(Permission.REPORT_READ)),
    ],
    start: datetime | None = None,
    end: datetime | None = None,
) -> Response:
    csv_text = await service.export_purchase_orders_csv(auth, start=start, end=end)
    return Response(
        content=csv_text,
        media_type="text/csv",
        headers={
            "Content-Disposition": 'attachment; filename="purchase-orders.csv"',
        },
    )
