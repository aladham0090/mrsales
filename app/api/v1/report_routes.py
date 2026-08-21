"""Reporting endpoints (Section 50). Thin controllers only."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends

from app.core.permissions import Permission
from app.dependencies import DbSession, StoreAuth, require_permission
from app.schemas.common import ERROR_RESPONSES, SuccessResponse, ok
from app.schemas.report import SalesDashboardResponse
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
