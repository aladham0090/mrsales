"""BusinessReportService — SQL reporting round.

Thin aggregation layer, same philosophy as ReportService/
InventoryReportService/SupplierReportService: every figure is exactly what
the database computed, assembled here into the response shape. Covers the
report categories with no existing service home: Executive Overview,
Customers, Profit & Loss, Payments, Staff, and AI Business Insights.
Products/Inventory/Supplier extensions live on their existing services
(inventory_report_service.py / supplier_report_service.py) so the button and
the AI tool for those never drift from the pre-existing ones.
"""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.security import AuthContext
from app.repositories.business_report_repository import (
    CustomersReportRepository,
    ExecutiveOverviewRepository,
    ExpenseRepository,
    InsightsRepository,
    PaymentsReportRepository,
    ProfitAndLossRepository,
    StaffReportRepository,
)
from app.repositories.inventory_report_repository import (
    InventoryReportRepository,
    SupplierReportRepository,
)
from app.schemas.business_report import (
    BusinessInsight,
    BusinessInsightsResponse,
    CustomerSummaryEntry,
    CustomersReportResponse,
    ExecutiveOverviewResponse,
    PaymentsReportResponse,
    PosCollectionEntry,
    ProfitAndLossResponse,
    StaffReportResponse,
    StaffSalesEntry,
)

_ZERO = Decimal("0")


class BusinessReportService:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._overview = ExecutiveOverviewRepository(session)
        self._customers = CustomersReportRepository(session)
        self._pnl = ProfitAndLossRepository(session)
        self._payments = PaymentsReportRepository(session)
        self._staff = StaffReportRepository(session)
        self._insights = InsightsRepository(session)
        self._inventory = InventoryReportRepository(session)
        self._suppliers = SupplierReportRepository(session)
        self._expense_repo = ExpenseRepository(session)

    # --- #1 Executive Overview ----------------------------------------------

    async def overview(
        self,
        auth: AuthContext,
        *,
        start: datetime | None = None,
        end: datetime | None = None,
    ) -> ExecutiveOverviewResponse:
        store_id = auth.require_store_id()
        totals = await self._overview.combined_sales_totals(
            store_id, start=start, end=end
        )
        payables_row = await self._overview.outstanding_payables(store_id)
        stock_value_row = await self._inventory.stock_value(store_id)

        return ExecutiveOverviewResponse(
            currency=settings.default_currency,
            online_order_count=totals["online_order_count"],
            online_revenue=totals["online_revenue"],
            pos_order_count=totals["pos_order_count"],
            pos_revenue=totals["pos_revenue"],
            total_revenue=totals["online_revenue"] + totals["pos_revenue"],
            units_sold=totals["units_sold"],
            stock_value=stock_value_row.stock_value,
            outstanding_payables=payables_row.outstanding_payables,
        )

    # --- #7 Customers ---------------------------------------------------------

    async def customers_report(
        self,
        auth: AuthContext,
        *,
        start: datetime | None = None,
        end: datetime | None = None,
        limit: int = 25,
        offset: int = 0,
    ) -> CustomersReportResponse:
        store_id = auth.require_store_id()
        summary = await self._customers.summary(store_id, start=start, end=end)
        top = await self._customers.top_customers(
            store_id, start=start, end=end, limit=limit, offset=offset
        )

        order_count = summary["order_count"]
        revenue = summary["revenue"]
        customer_count = summary["customer_count"]
        returning = summary["returning_customer_count"]

        return CustomersReportResponse(
            currency=settings.default_currency,
            customer_count=customer_count,
            returning_customer_count=returning,
            new_customer_count=summary["new_customer_count"],
            repeat_purchase_rate=(
                (Decimal(returning) / Decimal(customer_count)).quantize(Decimal("0.0001"))
                if customer_count
                else _ZERO
            ),
            order_count=order_count,
            revenue=revenue,
            average_order_value=(
                (revenue / order_count).quantize(Decimal("0.01"))
                if order_count
                else _ZERO
            ),
            top_customers=[
                CustomerSummaryEntry(
                    customer_id=row.customer_id,
                    customer_name=(
                        f"{row.first_name} {row.last_name}".strip()
                        if row.last_name
                        else row.first_name
                    ),
                    order_count=int(row.order_count or 0),
                    revenue=row.revenue,
                    last_order_at=row.last_order_at,
                )
                for row in top
            ],
        )

    _CUSTOMERS_EXPORT_HEADERS = (
        "customer_id",
        "customer_name",
        "order_count",
        "revenue",
        "last_order_at",
    )

    async def export_top_customers_rows(
        self,
        auth: AuthContext,
        *,
        start: datetime | None = None,
        end: datetime | None = None,
    ) -> tuple[tuple[str, ...], list[list]]:
        store_id = auth.require_store_id()
        rows = await self._customers.top_customers(
            store_id, start=start, end=end, limit=10_000, offset=0
        )
        return self._CUSTOMERS_EXPORT_HEADERS, [
            [
                str(row.customer_id),
                f"{row.first_name} {row.last_name}".strip()
                if row.last_name
                else row.first_name,
                row.order_count,
                row.revenue,
                row.last_order_at.isoformat() if row.last_order_at else "",
            ]
            for row in rows
        ]

    # --- #9 Profit & Loss -------------------------------------------------------

    async def profit_and_loss(
        self,
        auth: AuthContext,
        *,
        start: datetime | None = None,
        end: datetime | None = None,
    ) -> ProfitAndLossResponse:
        store_id = auth.require_store_id()
        pnl_row = await self._pnl.revenue_and_cogs(store_id, start=start, end=end)
        expense_start = start.date() if start else None
        expense_end = end.date() if end else None
        expense_totals = await self._expense_repo.total_approved(
            store_id, start=expense_start, end=expense_end
        )

        revenue = pnl_row["revenue"]
        cogs = pnl_row["cogs"]
        gross_profit = revenue - cogs
        expenses_total = expense_totals.total_amount

        return ProfitAndLossResponse(
            currency=settings.default_currency,
            revenue=revenue,
            cogs=cogs,
            gross_profit=gross_profit,
            gross_margin=(
                (gross_profit / revenue).quantize(Decimal("0.0001"))
                if revenue
                else None
            ),
            expenses_total=expenses_total,
            net_profit=gross_profit - expenses_total,
            lines_missing_cost=pnl_row["lines_missing_cost"],
            total_lines=pnl_row["total_lines"],
        )

    # --- #10 Payments -------------------------------------------------------------

    async def payments_report(
        self,
        auth: AuthContext,
        *,
        start: datetime | None = None,
        end: datetime | None = None,
    ) -> PaymentsReportResponse:
        store_id = auth.require_store_id()
        payables = await self._payments.payables_summary(store_id, start=start, end=end)
        outstanding = await self._payments.outstanding_payables_total(store_id)
        collections = await self._payments.pos_collections_by_method(
            store_id, start=start, end=end
        )

        return PaymentsReportResponse(
            currency=settings.default_currency,
            payables_amount_paid=payables.amount_paid,
            payables_payment_count=int(payables.payment_count or 0),
            outstanding_payables=outstanding.outstanding_payables,
            pos_collections_by_method=[
                PosCollectionEntry(
                    payment_method=row.payment_method,
                    order_count=int(row.order_count or 0),
                    amount=row.amount,
                )
                for row in collections
            ],
        )

    # --- #11 Staff -----------------------------------------------------------------

    async def staff_report(
        self,
        auth: AuthContext,
        *,
        start: datetime | None = None,
        end: datetime | None = None,
    ) -> StaffReportResponse:
        store_id = auth.require_store_id()
        rows = await self._staff.pos_sales_by_employee(store_id, start=start, end=end)
        return StaffReportResponse(
            currency=settings.default_currency,
            entries=[
                StaffSalesEntry(
                    user_id=row.user_id,
                    email=row.email,
                    order_count=int(row.order_count or 0),
                    sales_total=row.sales_total,
                )
                for row in rows
            ],
        )

    # --- #13 AI Business Insights -----------------------------------------------

    async def insights(self, auth: AuthContext) -> BusinessInsightsResponse:
        """Rule-based checks over data the other reports already compute,
        each carrying its own evidence — never a number invented for this
        response (the blueprint's own stated principle)."""
        store_id = auth.require_store_id()
        insights: list[BusinessInsight] = []

        attention = await self._inventory.products_needing_attention(store_id, limit=10)
        out_of_stock = [p for p in attention if p.stock_quantity <= 0]
        if out_of_stock:
            insights.append(
                BusinessInsight(
                    kind="inventory_risk",
                    title=f"{len(out_of_stock)} product(s) out of stock",
                    detail=(
                        "These products have zero stock and cannot be sold "
                        "until restocked."
                    ),
                    evidence={
                        "products": [
                            {"product_id": str(p.id), "product_name": p.name}
                            for p in out_of_stock
                        ]
                    },
                    date_range_note="as of now",
                )
            )

        outstanding = await self._suppliers.outstanding_purchase_orders(
            store_id, as_of=datetime.now(timezone.utc).date(), limit=10
        )
        overdue = [row for row in outstanding if row.due_date and row.due_date < datetime.now(timezone.utc).date()]
        if overdue:
            total_overdue = sum((row.remaining_amount for row in overdue), _ZERO)
            insights.append(
                BusinessInsight(
                    kind="overdue_payables",
                    title=f"{len(overdue)} overdue purchase order(s)",
                    detail=(
                        f"{total_overdue} {settings.default_currency} is owed "
                        "to suppliers past its due date."
                    ),
                    evidence={
                        "purchase_orders": [
                            {
                                "po_number": row.po_number,
                                "supplier_name": row.supplier_name,
                                "remaining_amount": str(row.remaining_amount),
                                "due_date": row.due_date.isoformat(),
                            }
                            for row in overdue
                        ]
                    },
                    date_range_note="as of now",
                )
            )

        return BusinessInsightsResponse(
            generated_at=datetime.now(timezone.utc), insights=insights
        )
