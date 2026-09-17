"""Reporting endpoints (Section 50). Thin controllers only."""

from __future__ import annotations

import csv
import io
from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response

from app.core.enums import OrderStatus, ReportExportFormat, StockFilter
from app.core.exceptions import ValidationException
from app.core.permissions import Permission
from app.core.report_export import rows_to_pdf, rows_to_xlsx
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
    ProductStockListResponse,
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
    "/inventory/stock",
    response_model=SuccessResponse[ProductStockListResponse],
    summary="Product list behind one inventory dashboard tile",
    description=(
        "Every product matching one stock filter (in stock, low stock, or "
        "out of stock), paged. This is the report opened by tapping a "
        "tile on the inventory dashboard — a plain SQL filter, no stock "
        "value calculation."
    ),
)
async def inventory_stock_by_filter(
    stock_filter: StockFilter,
    service: InventoryReportServiceDep,
    auth: Annotated[StoreAuth, Depends(require_permission(Permission.REPORT_READ))],
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> dict:
    result = await service.stock_by_filter(
        auth, stock_filter, limit=limit, offset=offset
    )
    return ok(result)


@router.get(
    "/export/inventory/stock",
    summary="Export the product list behind one inventory dashboard tile",
    description=(
        "Every product matching one stock filter (in stock, low stock, or "
        "out of stock), unpaged, in the chosen format. The download counterpart "
        "of GET /reports/inventory/stock."
    ),
)
async def export_inventory_stock_by_filter(
    stock_filter: StockFilter,
    service: InventoryReportServiceDep,
    auth: Annotated[
        AuthContext,
        Depends(require_permission_allow_query_token(Permission.REPORT_READ)),
    ],
    format: ReportExportFormat = ReportExportFormat.CSV,
) -> Response:
    headers, rows = await service.export_stock_by_filter_rows(auth, stock_filter)
    return _export_response(
        f"inventory-{stock_filter.value.lower()}", format, "Inventory", headers, rows
    )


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


# --- format-choice exports (Enhance.txt item 6) -----------------------------
#
# The routes above stay as-is (CSV only, pre-existing URLs). These add the
# Excel/PDF choice the owner asked for, built on the same `*_rows()` data the
# CSV writers use, so all three formats of one report can never disagree.

_MEDIA_TYPES = {
    ReportExportFormat.CSV: "text/csv",
    ReportExportFormat.XLSX: (
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    ),
    ReportExportFormat.PDF: "application/pdf",
}


def _export_response(
    filename_stem: str,
    fmt: ReportExportFormat,
    title: str,
    headers: tuple[str, ...],
    rows: list[list],
) -> Response:
    if fmt is ReportExportFormat.CSV:
        buffer = io.StringIO()
        writer = csv.writer(buffer)
        writer.writerow(headers)
        writer.writerows(rows)
        content: str | bytes = buffer.getvalue()
    elif fmt is ReportExportFormat.XLSX:
        content = rows_to_xlsx(headers, rows)
    else:
        try:
            content = rows_to_pdf(title, headers, rows)
        except ValueError as exc:
            raise ValidationException(str(exc), error_code="REPORT_TOO_WIDE_FOR_PDF") from exc

    extension = fmt.value.lower()
    return Response(
        content=content,
        media_type=_MEDIA_TYPES[fmt],
        headers={
            "Content-Disposition": f'attachment; filename="{filename_stem}.{extension}"',
        },
    )


@router.get(
    "/export/orders",
    summary="Export the caller's store orders",
    description=(
        "One row per order line item, over an optional date window and "
        "status filter, in the chosen format (CSV, Excel, or PDF). Accepts "
        "the access token via `?access_token=` as well as the Authorization "
        "header, for plain browser navigation."
    ),
)
async def export_orders(
    service: ReportServiceDep,
    auth: Annotated[
        AuthContext,
        Depends(require_permission_allow_query_token(Permission.REPORT_READ)),
    ],
    format: ReportExportFormat = ReportExportFormat.CSV,
    start: datetime | None = None,
    end: datetime | None = None,
    order_status: OrderStatus | None = None,
) -> Response:
    headers, rows = await service.export_orders_rows(
        auth, start=start, end=end, status=order_status
    )
    return _export_response("orders", format, "Orders", headers, rows)


@router.get(
    "/export/inventory",
    summary="Export the caller's store inventory",
    description=(
        "Current stock for every product, in the chosen format (CSV, Excel, "
        "or PDF). Accepts the access token via `?access_token=` as well as "
        "the Authorization header, for plain browser navigation."
    ),
)
async def export_inventory(
    service: InventoryReportServiceDep,
    auth: Annotated[
        AuthContext,
        Depends(require_permission_allow_query_token(Permission.REPORT_READ)),
    ],
    format: ReportExportFormat = ReportExportFormat.CSV,
) -> Response:
    headers, rows = await service.export_inventory_rows(auth)
    return _export_response("inventory", format, "Inventory", headers, rows)


@router.get(
    "/export/purchase-orders",
    summary="Export the caller's store purchase orders",
    description=(
        "One row per purchase order line, over an optional date window, in "
        "the chosen format (CSV, Excel, or PDF). Accepts the access token "
        "via `?access_token=` as well as the Authorization header, for "
        "plain browser navigation."
    ),
)
async def export_purchase_orders(
    service: SupplierReportServiceDep,
    auth: Annotated[
        AuthContext,
        Depends(require_permission_allow_query_token(Permission.REPORT_READ)),
    ],
    format: ReportExportFormat = ReportExportFormat.CSV,
    start: datetime | None = None,
    end: datetime | None = None,
) -> Response:
    headers, rows = await service.export_purchase_orders_rows(
        auth, start=start, end=end
    )
    return _export_response("purchase-orders", format, "Purchase Orders", headers, rows)
