"""SQL reporting round — endpoints with no existing report route home.

Financial reports (Expenses, Profit & Loss, Payments) require
`FINANCE_REPORT_READ` (OWNER-only) rather than the broader `REPORT_READ` —
these expose real money figures beyond sales/inventory/purchasing volume,
same tier as HR/purchase-order-finalization. Executive Overview, Customers,
and Staff use `REPORT_READ` (MANAGER+), matching the existing sales/
inventory/supplier reports they sit alongside.
"""

from __future__ import annotations

from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from fastapi.responses import Response

from app.api.v1.report_routes import _export_response
from app.core.enums import ReportExportFormat
from app.core.permissions import Permission
from app.dependencies import (
    ClientIp,
    DbSession,
    StoreAuth,
    require_permission,
    require_permission_allow_query_token,
)
from app.core.security import AuthContext
from app.schemas.business_report import (
    BusinessInsightsResponse,
    CampaignPerformanceCreateRequest,
    CampaignPerformanceListResponse,
    CampaignPerformanceResponse,
    CustomersReportResponse,
    ExecutiveOverviewResponse,
    ExpenseCreateRequest,
    ExpenseResponse,
    ExpensesReportResponse,
    ExpenseUpdateRequest,
    ForecastResponse,
    OnTimeDeliveryResponse,
    OutstandingAgingResponse,
    PaymentsReportResponse,
    ProductPerformanceResponse,
    ProductPriceHistoryResponse,
    ProfitAndLossResponse,
    SlowMoversResponse,
    StaffReportResponse,
    StockAgingResponse,
    StockLedgerResponse,
    SupplierCostMovementResponse,
)
from app.schemas.common import ERROR_RESPONSES, SuccessResponse, ok
from app.services.business_report_service import BusinessReportService
from app.services.campaign_performance_service import CampaignPerformanceService
from app.services.expense_service import ExpenseService
from app.services.inventory_report_service import InventoryReportService
from app.services.supplier_report_service import SupplierReportService

router = APIRouter(prefix="/reports", tags=["business-reports"], responses=ERROR_RESPONSES)
expense_router = APIRouter(prefix="/expenses", tags=["expenses"], responses=ERROR_RESPONSES)
campaign_performance_router = APIRouter(
    prefix="/campaigns", tags=["campaigns"], responses=ERROR_RESPONSES
)


def get_business_report_service(session: DbSession) -> BusinessReportService:
    return BusinessReportService(session)


def get_expense_service(session: DbSession) -> ExpenseService:
    return ExpenseService(session)


def get_inventory_report_service(session: DbSession) -> InventoryReportService:
    return InventoryReportService(session)


def get_supplier_report_service(session: DbSession) -> SupplierReportService:
    return SupplierReportService(session)


def get_campaign_performance_service(session: DbSession) -> CampaignPerformanceService:
    return CampaignPerformanceService(session)


_ReportRead = Annotated[
    StoreAuth, Depends(require_permission(Permission.REPORT_READ))
]
_FinanceRead = Annotated[
    StoreAuth, Depends(require_permission(Permission.FINANCE_REPORT_READ))
]
_ExpenseWrite = Annotated[
    StoreAuth, Depends(require_permission(Permission.EXPENSE_MANAGE))
]
_CampaignManage = Annotated[
    StoreAuth, Depends(require_permission(Permission.CAMPAIGN_MANAGE))
]

Limit25 = Annotated[int, Query(ge=1, le=100)]


# --- #1 Executive Overview ---------------------------------------------------


@router.get(
    "/overview",
    response_model=SuccessResponse[ExecutiveOverviewResponse],
    summary="Executive overview: combined sales, units, stock value, payables",
)
async def executive_overview(
    service: Annotated[BusinessReportService, Depends(get_business_report_service)],
    auth: _ReportRead,
    start: datetime | None = None,
    end: datetime | None = None,
) -> dict:
    return ok(await service.overview(auth, start=start, end=end))


# --- #4 Supplier extensions --------------------------------------------------


@router.get(
    "/suppliers/cost-movement/{product_id}",
    response_model=SuccessResponse[SupplierCostMovementResponse],
    summary="Unit cost for one product across purchase orders over time",
)
async def supplier_cost_movement(
    product_id: UUID,
    service: Annotated[SupplierReportService, Depends(get_supplier_report_service)],
    auth: _ReportRead,
    supplier_id: UUID | None = None,
    limit: Limit25 = 25,
) -> dict:
    return ok(
        await service.cost_movement(
            auth, product_id, supplier_id=supplier_id, limit=limit
        )
    )


@router.get(
    "/suppliers/on-time-delivery",
    response_model=SuccessResponse[OnTimeDeliveryResponse],
    summary="Share of purchase orders received by their expected delivery date",
)
async def supplier_on_time_delivery(
    service: Annotated[SupplierReportService, Depends(get_supplier_report_service)],
    auth: _ReportRead,
    supplier_id: UUID | None = None,
    start: datetime | None = None,
    end: datetime | None = None,
) -> dict:
    return ok(
        await service.on_time_delivery(
            auth, supplier_id=supplier_id, start=start, end=end
        )
    )


@router.get(
    "/suppliers/outstanding-aging",
    response_model=SuccessResponse[OutstandingAgingResponse],
    summary="Outstanding payables bucketed by days overdue",
)
async def supplier_outstanding_aging(
    service: Annotated[SupplierReportService, Depends(get_supplier_report_service)],
    auth: _ReportRead,
) -> dict:
    return ok(await service.outstanding_aging(auth))


# --- #5 Inventory extensions --------------------------------------------------


@router.get(
    "/inventory/ledger",
    response_model=SuccessResponse[StockLedgerResponse],
    summary="Every stock movement across the store, most recent first",
)
async def inventory_ledger(
    service: Annotated[InventoryReportService, Depends(get_inventory_report_service)],
    auth: _ReportRead,
    start: datetime | None = None,
    end: datetime | None = None,
    limit: Limit25 = 25,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> dict:
    return ok(
        await service.stock_ledger(
            auth, start=start, end=end, limit=limit, offset=offset
        )
    )


@router.get(
    "/inventory/aging",
    response_model=SuccessResponse[StockAgingResponse],
    summary="Days since each product's last inbound stock movement",
)
async def inventory_aging(
    service: Annotated[InventoryReportService, Depends(get_inventory_report_service)],
    auth: _ReportRead,
    limit: Limit25 = 25,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> dict:
    return ok(await service.stock_aging(auth, limit=limit, offset=offset))


@router.get(
    "/inventory/forecast",
    response_model=SuccessResponse[ForecastResponse],
    summary="Products projected to run out, from current demand and incoming stock",
)
async def inventory_forecast(
    service: Annotated[InventoryReportService, Depends(get_inventory_report_service)],
    auth: _ReportRead,
    lookback_days: Annotated[int, Query(ge=1, le=365)] = 30,
    forecast_horizon_days: Annotated[int, Query(ge=1, le=90)] = 14,
) -> dict:
    return ok(
        await service.forecast(
            auth,
            lookback_days=lookback_days,
            forecast_horizon_days=forecast_horizon_days,
        )
    )


# --- #6 Products ---------------------------------------------------------------


@router.get(
    "/products/performance",
    response_model=SuccessResponse[ProductPerformanceResponse],
    summary="Units, revenue, and gross profit per product",
)
async def products_performance(
    service: Annotated[InventoryReportService, Depends(get_inventory_report_service)],
    auth: _ReportRead,
    start: datetime | None = None,
    end: datetime | None = None,
    limit: Limit25 = 25,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> dict:
    return ok(
        await service.product_performance(
            auth, start=start, end=end, limit=limit, offset=offset
        )
    )


@router.get(
    "/products/slow-movers",
    response_model=SuccessResponse[SlowMoversResponse],
    summary="Active products with no sale in the given idle window",
)
async def products_slow_movers(
    service: Annotated[InventoryReportService, Depends(get_inventory_report_service)],
    auth: _ReportRead,
    idle_days: Annotated[int, Query(ge=1, le=365)] = 30,
    limit: Limit25 = 25,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> dict:
    return ok(
        await service.slow_movers(
            auth, idle_days=idle_days, limit=limit, offset=offset
        )
    )


@router.get(
    "/products/{product_id}/price-history",
    response_model=SuccessResponse[ProductPriceHistoryResponse],
    summary="Price changes recorded for one product",
)
async def product_price_history(
    product_id: UUID,
    service: Annotated[InventoryReportService, Depends(get_inventory_report_service)],
    auth: _ReportRead,
    limit: Limit25 = 25,
) -> dict:
    return ok(await service.price_history(auth, product_id, limit=limit))


# --- #7 Customers -----------------------------------------------------------------


@router.get(
    "/customers",
    response_model=SuccessResponse[CustomersReportResponse],
    summary="Customer order behaviour: repeat rate, new vs returning, top customers",
)
async def customers_report(
    service: Annotated[BusinessReportService, Depends(get_business_report_service)],
    auth: _ReportRead,
    start: datetime | None = None,
    end: datetime | None = None,
    limit: Limit25 = 25,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> dict:
    return ok(
        await service.customers_report(
            auth, start=start, end=end, limit=limit, offset=offset
        )
    )


# --- #9 Profit & Loss -----------------------------------------------------------


@router.get(
    "/profit-and-loss",
    response_model=SuccessResponse[ProfitAndLossResponse],
    summary="Revenue, COGS, gross profit, expenses, and net profit for a window",
)
async def profit_and_loss(
    service: Annotated[BusinessReportService, Depends(get_business_report_service)],
    auth: _FinanceRead,
    start: datetime | None = None,
    end: datetime | None = None,
) -> dict:
    return ok(await service.profit_and_loss(auth, start=start, end=end))


# --- #10 Payments -----------------------------------------------------------------


@router.get(
    "/payments",
    response_model=SuccessResponse[PaymentsReportResponse],
    summary="Supplier payments, outstanding payables, and POS collections by method",
)
async def payments_report(
    service: Annotated[BusinessReportService, Depends(get_business_report_service)],
    auth: _FinanceRead,
    start: datetime | None = None,
    end: datetime | None = None,
) -> dict:
    return ok(await service.payments_report(auth, start=start, end=end))


# --- #11 Staff -----------------------------------------------------------------


@router.get(
    "/staff",
    response_model=SuccessResponse[StaffReportResponse],
    summary="POS sales attributed to each employee",
)
async def staff_report(
    service: Annotated[BusinessReportService, Depends(get_business_report_service)],
    auth: _ReportRead,
    start: datetime | None = None,
    end: datetime | None = None,
) -> dict:
    return ok(await service.staff_report(auth, start=start, end=end))


# --- #13 AI Business Insights -----------------------------------------------------


@router.get(
    "/insights",
    response_model=SuccessResponse[BusinessInsightsResponse],
    summary="Rule-based flags over the store's own report data, each with evidence",
)
async def business_insights(
    service: Annotated[BusinessReportService, Depends(get_business_report_service)],
    auth: _ReportRead,
) -> dict:
    return ok(await service.insights(auth))


# --- #8 Expenses (separate router: /expenses, not /reports/expenses) --------


@expense_router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    response_model=SuccessResponse[ExpenseResponse],
    summary="Record a business expense",
)
async def create_expense(
    payload: ExpenseCreateRequest,
    service: Annotated[ExpenseService, Depends(get_expense_service)],
    ip: ClientIp,
    auth: _ExpenseWrite,
) -> dict:
    expense = await service.create(auth, payload, ip_address=ip)
    return ok(ExpenseResponse.model_validate(expense), message="Expense recorded")


@expense_router.get(
    "",
    response_model=SuccessResponse[ExpensesReportResponse],
    summary="Expenses report: totals by category plus the underlying rows",
)
async def list_expenses(
    service: Annotated[ExpenseService, Depends(get_expense_service)],
    auth: Annotated[
        StoreAuth, Depends(require_permission(Permission.FINANCE_REPORT_READ))
    ],
    start: Annotated[datetime | None, Query()] = None,
    end: Annotated[datetime | None, Query()] = None,
    category: str | None = None,
    limit: Limit25 = 25,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> dict:
    start_date = start.date() if start else None
    end_date = end.date() if end else None
    return ok(
        await service.report(
            auth,
            start=start_date,
            end=end_date,
            category=category,
            limit=limit,
            offset=offset,
        )
    )


@expense_router.patch(
    "/{expense_id}",
    response_model=SuccessResponse[ExpenseResponse],
    summary="Edit an expense",
)
async def update_expense(
    expense_id: UUID,
    payload: ExpenseUpdateRequest,
    service: Annotated[ExpenseService, Depends(get_expense_service)],
    ip: ClientIp,
    auth: _ExpenseWrite,
) -> dict:
    expense = await service.update(auth, expense_id, payload, ip_address=ip)
    return ok(ExpenseResponse.model_validate(expense), message="Expense updated")


@expense_router.delete(
    "/{expense_id}",
    response_model=SuccessResponse[None],
    summary="Delete an expense",
)
async def delete_expense(
    expense_id: UUID,
    service: Annotated[ExpenseService, Depends(get_expense_service)],
    ip: ClientIp,
    auth: _ExpenseWrite,
) -> dict:
    await service.delete(auth, expense_id, ip_address=ip)
    return ok(None, message="Expense deleted")


# --- #12 Campaigns performance (separate router: /campaigns/{id}/performance) --


@campaign_performance_router.post(
    "/{campaign_id}/performance",
    status_code=status.HTTP_201_CREATED,
    response_model=SuccessResponse[CampaignPerformanceResponse],
    summary="Manually report a campaign's actual spend, leads, conversions, and revenue",
    description=(
        "There is no ad-platform integration pulling real numbers in - this "
        "endpoint exists so the owner can log what a campaign actually did "
        "after running it elsewhere (Facebook Ads Manager etc.)."
    ),
)
async def record_campaign_performance(
    campaign_id: UUID,
    payload: CampaignPerformanceCreateRequest,
    service: Annotated[
        CampaignPerformanceService, Depends(get_campaign_performance_service)
    ],
    ip: ClientIp,
    auth: _CampaignManage,
) -> dict:
    entry = await service.record(auth, campaign_id, payload, ip_address=ip)
    listing = await service.list_for_campaign(auth, campaign_id)
    created = next(e for e in listing.entries if e.id == entry.id)
    return ok(created, message="Campaign performance recorded")


@campaign_performance_router.get(
    "/{campaign_id}/performance",
    response_model=SuccessResponse[CampaignPerformanceListResponse],
    summary="A campaign's manually-reported performance history and overall ROAS",
)
async def list_campaign_performance(
    campaign_id: UUID,
    service: Annotated[
        CampaignPerformanceService, Depends(get_campaign_performance_service)
    ],
    auth: _CampaignManage,
) -> dict:
    return ok(await service.list_for_campaign(auth, campaign_id))


# --- downloads beyond the inline row limit (Enhance.txt item 6 pattern) -----
#
# Same contract as the Enhance-round reports: every list-shaped SQL-round
# report that can exceed the inline row limit gets a matching unpaged
# download in the caller's choice of CSV/Excel/PDF, reusing the shared
# export utility so a report's screen figure and its download can never
# disagree.

_ExportAuth = Annotated[
    AuthContext, Depends(require_permission_allow_query_token(Permission.REPORT_READ))
]
_FinanceExportAuth = Annotated[
    AuthContext,
    Depends(require_permission_allow_query_token(Permission.FINANCE_REPORT_READ)),
]


@router.get(
    "/export/products/performance",
    summary="Export product performance (units, revenue, gross profit)",
)
async def export_products_performance(
    service: Annotated[InventoryReportService, Depends(get_inventory_report_service)],
    auth: _ExportAuth,
    format: ReportExportFormat = ReportExportFormat.CSV,
    start: datetime | None = None,
    end: datetime | None = None,
) -> Response:
    headers, rows = await service.export_product_performance_rows(
        auth, start=start, end=end
    )
    return _export_response("product-performance", format, "Product Performance", headers, rows)


@router.get(
    "/export/products/slow-movers",
    summary="Export slow-moving / dead-stock products",
)
async def export_products_slow_movers(
    service: Annotated[InventoryReportService, Depends(get_inventory_report_service)],
    auth: _ExportAuth,
    format: ReportExportFormat = ReportExportFormat.CSV,
    idle_days: Annotated[int, Query(ge=1, le=365)] = 30,
) -> Response:
    headers, rows = await service.export_slow_movers_rows(auth, idle_days=idle_days)
    return _export_response("slow-movers", format, "Slow Movers", headers, rows)


@router.get(
    "/export/inventory/ledger",
    summary="Export the full stock movement ledger",
)
async def export_inventory_ledger(
    service: Annotated[InventoryReportService, Depends(get_inventory_report_service)],
    auth: _ExportAuth,
    format: ReportExportFormat = ReportExportFormat.CSV,
    start: datetime | None = None,
    end: datetime | None = None,
) -> Response:
    headers, rows = await service.export_stock_ledger_rows(auth, start=start, end=end)
    return _export_response("stock-ledger", format, "Stock Ledger", headers, rows)


@router.get(
    "/export/customers",
    summary="Export customers ranked by revenue",
)
async def export_customers(
    service: Annotated[BusinessReportService, Depends(get_business_report_service)],
    auth: _ExportAuth,
    format: ReportExportFormat = ReportExportFormat.CSV,
    start: datetime | None = None,
    end: datetime | None = None,
) -> Response:
    headers, rows = await service.export_top_customers_rows(auth, start=start, end=end)
    return _export_response("customers", format, "Customers", headers, rows)


@expense_router.get(
    "/export",
    summary="Export expenses",
)
async def export_expenses(
    service: Annotated[ExpenseService, Depends(get_expense_service)],
    auth: _FinanceExportAuth,
    format: ReportExportFormat = ReportExportFormat.CSV,
    start: datetime | None = None,
    end: datetime | None = None,
    category: str | None = None,
) -> Response:
    start_date = start.date() if start else None
    end_date = end.date() if end else None
    headers, rows = await service.export_rows(
        auth, start=start_date, end=end_date, category=category
    )
    return _export_response("expenses", format, "Expenses", headers, rows)
