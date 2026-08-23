"""Reporting endpoints (Section 50). Thin controllers only."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends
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
from app.schemas.report import RevenueTimeseriesResponse, SalesDashboardResponse
from app.services.report_service import ReportService

router = APIRouter(prefix="/reports", tags=["reports"], responses=ERROR_RESPONSES)


def get_report_service(session: DbSession) -> ReportService:
    return ReportService(session)


ReportServiceDep = Annotated[ReportService, Depends(get_report_service)]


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
