"""ReportService — Section 50.

Thin aggregation layer over `OrderRepository`'s deterministic SQL. No
business logic lives here beyond assembling the dashboard shape; every number
is exactly what the database computed.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.enums import OrderStatus
from app.core.security import AuthContext
from app.repositories.order_repository import OrderRepository
from app.schemas.report import (
    SalesDashboardResponse,
    SalesSummaryResponse,
    StatusBreakdownEntry,
    TopProductEntry,
)

# Cancelled/failed orders never contributed real revenue; reports exclude them
# by default so a store's dashboard reflects sales, not attempts.
_REVENUE_STATUSES = (
    OrderStatus.CONFIRMED,
    OrderStatus.PROCESSING,
    OrderStatus.OUT_FOR_DELIVERY,
    OrderStatus.DELIVERED,
)


class ReportService:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._orders = OrderRepository(session)

    async def sales_dashboard(
        self,
        auth: AuthContext,
        *,
        start: datetime | None = None,
        end: datetime | None = None,
    ) -> SalesDashboardResponse:
        store_id = auth.require_store_id()

        summary_row = await self._orders.sales_summary(
            store_id, start=start, end=end, statuses=_REVENUE_STATUSES
        )
        breakdown_rows = await self._orders.status_breakdown(
            store_id, start=start, end=end
        )
        top_product_rows = await self._orders.top_products(
            store_id, start=start, end=end, statuses=_REVENUE_STATUSES
        )
        distinct_customers = await self._orders.distinct_customer_count(
            store_id, start=start, end=end
        )

        return SalesDashboardResponse(
            summary=SalesSummaryResponse(
                order_count=summary_row.order_count,
                subtotal=summary_row.subtotal,
                discount_total=summary_row.discount_total,
                delivery_fee=summary_row.delivery_fee,
                revenue=summary_row.revenue,
            ),
            status_breakdown=[
                StatusBreakdownEntry(status=row.status, order_count=row.order_count)
                for row in breakdown_rows
            ],
            top_products=[
                TopProductEntry(
                    product_id=row.product_id,
                    product_name=row.product_name,
                    units_sold=row.units_sold,
                    revenue=row.revenue,
                )
                for row in top_product_rows
            ],
            distinct_customers=distinct_customers,
        )
