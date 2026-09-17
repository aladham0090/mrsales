"""ReportService — Section 50.

Thin aggregation layer over `OrderRepository`'s deterministic SQL. No
business logic lives here beyond assembling the dashboard shape; every number
is exactly what the database computed.
"""

from __future__ import annotations

import csv
import io
from datetime import datetime, timedelta, timezone

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.enums import OrderStatus
from app.core.security import AuthContext
from app.repositories.order_repository import OrderRepository
from app.repositories.pos_order_repository import (
    PosOrderRepository,
    StoreCashMovementRepository,
)
from app.schemas.report import (
    PosSalesSummary,
    RevenuePoint,
    RevenueTimeseriesResponse,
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
        self._pos = PosOrderRepository(session)
        self._cash = StoreCashMovementRepository(session)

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

        # V1.0.0.5: in-store POS sales for the same window, plus the running
        # cash-pool balance. A separate block so the online-order numbers
        # above are unchanged.
        pos_row = await self._pos.window_summary(store_id, start=start, end=end)
        pos_pool = await self._cash.pool_balance(store_id)

        return SalesDashboardResponse(
            summary=SalesSummaryResponse(
                order_count=summary_row.order_count,
                subtotal=summary_row.subtotal,
                discount_total=summary_row.discount_total,
                delivery_fee=summary_row.delivery_fee,
                revenue=summary_row.revenue,
                currency=summary_row.currency or settings.default_currency,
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
            pos=PosSalesSummary(
                order_count=pos_row["order_count"],
                revenue=pos_row["revenue"],
                voided_count=pos_row["voided_count"],
                voided_total=pos_row["voided_total"],
                cash_pool_balance=pos_pool or 0,
                currency=pos_row["currency"] or settings.default_currency,
            ),
        )

    async def revenue_timeseries(
        self,
        auth: AuthContext,
        *,
        start: datetime | None = None,
        end: datetime | None = None,
    ) -> RevenueTimeseriesResponse:
        """Daily revenue for a chart. Defaults to the trailing 30 days so a
        caller with no window gets something plottable rather than a single
        all-time bucket."""
        store_id = auth.require_store_id()
        if start is None and end is None:
            end = datetime.now(timezone.utc)
            start = end - timedelta(days=30)

        rows = await self._orders.daily_revenue_series(
            store_id, start=start, end=end, statuses=_REVENUE_STATUSES
        )
        by_day = {row.day.date().isoformat(): row for row in rows}

        points: list[RevenuePoint] = []
        if start is not None and end is not None:
            cursor = start.date()
            last_day = end.date()
            # end is exclusive elsewhere (_apply_window uses <), but a report
            # window is naturally inclusive of its last day for a human
            # reading a chart, so walk through end.date() itself.
            while cursor <= last_day:
                key = cursor.isoformat()
                row = by_day.get(key)
                points.append(
                    RevenuePoint(
                        date=key,
                        order_count=row.order_count if row else 0,
                        revenue=row.revenue if row else 0,
                    )
                )
                cursor += timedelta(days=1)
        else:
            points = [
                RevenuePoint(
                    date=row.day.date().isoformat(),
                    order_count=row.order_count,
                    revenue=row.revenue,
                )
                for row in rows
            ]

        return RevenueTimeseriesResponse(points=points)

    _ORDER_EXPORT_HEADERS = (
        "order_id",
        "created_at",
        "status",
        "customer_id",
        "product_name",
        "quantity",
        "unit_price",
        "discount",
        "line_total",
        "order_subtotal",
        "order_discount_total",
        "order_delivery_fee",
        "order_total",
        "currency",
    )

    async def export_orders_rows(
        self,
        auth: AuthContext,
        *,
        start: datetime | None = None,
        end: datetime | None = None,
        status: OrderStatus | None = None,
    ) -> tuple[tuple[str, ...], list[list]]:
        """Header row + every order line, for any export format. Reads
        happen while the request's session is still open (Section 32); the
        caller (CSV/XLSX/PDF builder) never awaits the DB again."""
        store_id = auth.require_store_id()
        rows: list[list] = []
        async for row in self._orders.iter_export_rows(
            store_id, start=start, end=end, status=status
        ):
            rows.append(
                [
                    str(row.order_id),
                    row.created_at.isoformat(),
                    row.status.value,
                    str(row.customer_id),
                    row.product_name_snapshot,
                    row.quantity,
                    row.unit_price_snapshot,
                    row.discount_snapshot,
                    row.line_total,
                    row.subtotal,
                    row.discount_total,
                    row.delivery_fee,
                    row.total,
                    row.currency,
                ]
            )
        return self._ORDER_EXPORT_HEADERS, rows

    async def export_orders_csv(
        self,
        auth: AuthContext,
        *,
        start: datetime | None = None,
        end: datetime | None = None,
        status: OrderStatus | None = None,
    ) -> str:
        """Every order line, one CSV row per item, for the caller's store."""
        headers, rows = await self.export_orders_rows(
            auth, start=start, end=end, status=status
        )
        buffer = io.StringIO()
        writer = csv.writer(buffer)
        writer.writerow(headers)
        writer.writerows(rows)
        return buffer.getvalue()
