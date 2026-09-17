"""SupplierReportService — the purchasing side of reporting.

Thin aggregation over deterministic SQL, exactly like `ReportService`. The
same methods back both the dashboard button and the AI tool.
"""

from __future__ import annotations

import csv
import io
import uuid
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.exceptions import ProductNotFoundException, SupplierNotFoundException
from app.core.security import AuthContext
from app.repositories.inventory_report_repository import SupplierReportRepository
from app.repositories.product_repository import ProductRepository
from app.repositories.supplier_repository import SupplierRepository
from app.schemas.business_report import (
    AgingBucket,
    CostMovementPoint,
    OnTimeDeliveryResponse,
    OutstandingAgingResponse,
    SupplierCostMovementResponse,
)
from app.schemas.inventory_report import (
    OutstandingPurchaseOrderEntry,
    SupplierSpendEntry,
    SupplierSpendResponse,
)


class SupplierReportService:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._reports = SupplierReportRepository(session)
        self._suppliers = SupplierRepository(session)
        self._products = ProductRepository(session)

    async def spend_summary(
        self,
        auth: AuthContext,
        *,
        supplier_id: uuid.UUID | None = None,
        start: datetime | None = None,
        end: datetime | None = None,
    ) -> SupplierSpendResponse:
        store_id = auth.require_store_id()

        if supplier_id is not None:
            supplier = await self._suppliers.get_for_store(supplier_id, store_id)
            if supplier is None:
                raise SupplierNotFoundException()

        by_supplier = await self._reports.spend_by_supplier(
            store_id, start=start, end=end, supplier_id=supplier_id
        )
        totals = await self._reports.spend_totals(store_id, start=start, end=end)
        today = datetime.now(timezone.utc).date()
        outstanding = await self._reports.outstanding_purchase_orders(
            store_id, as_of=today
        )

        return SupplierSpendResponse(
            purchase_order_count=int(totals.purchase_order_count or 0),
            total_cost=totals.total_cost,
            amount_paid=totals.amount_paid,
            remaining_amount=totals.remaining_amount,
            currency=settings.default_currency,
            by_supplier=[
                SupplierSpendEntry(
                    supplier_id=row.supplier_id,
                    supplier_name=row.supplier_name,
                    purchase_order_count=int(row.purchase_order_count or 0),
                    total_cost=row.total_cost,
                    amount_paid=row.amount_paid,
                    remaining_amount=row.remaining_amount,
                )
                for row in by_supplier
            ],
            outstanding=[
                OutstandingPurchaseOrderEntry(
                    purchase_order_id=row.purchase_order_id,
                    po_number=row.po_number,
                    supplier_id=row.supplier_id,
                    supplier_name=row.supplier_name,
                    total_cost=row.total_cost,
                    amount_paid=row.amount_paid,
                    remaining_amount=row.remaining_amount,
                    due_date=row.due_date,
                    payment_status=row.payment_status,
                    is_overdue=row.due_date is not None and row.due_date < today,
                )
                for row in outstanding
            ],
        )

    _PURCHASE_ORDER_EXPORT_HEADERS = (
        "purchase_order_id",
        "po_number",
        "created_at",
        "status",
        "payment_status",
        "supplier_name",
        "product_name",
        "quantity_ordered",
        "quantity_received",
        "unit_cost",
        "line_total",
        "po_total_cost",
        "po_amount_paid",
        "po_remaining_amount",
        "due_date",
    )

    async def export_purchase_orders_rows(
        self,
        auth: AuthContext,
        *,
        start: datetime | None = None,
        end: datetime | None = None,
    ) -> tuple[tuple[str, ...], list[list]]:
        """Header row + one row per purchase order line, for any export
        format."""
        store_id = auth.require_store_id()
        rows: list[list] = []
        for row in await self._reports.purchase_order_export_rows(
            store_id, start=start, end=end
        ):
            rows.append(
                [
                    str(row.purchase_order_id),
                    row.po_number,
                    row.created_at.isoformat(),
                    row.status.value,
                    row.payment_status.value,
                    row.supplier_name,
                    row.product_name,
                    row.quantity_ordered,
                    row.quantity_received,
                    row.unit_cost,
                    row.line_total,
                    row.total_cost,
                    row.amount_paid,
                    row.remaining_amount,
                    row.due_date.isoformat() if row.due_date else "",
                ]
            )
        return self._PURCHASE_ORDER_EXPORT_HEADERS, rows

    async def export_purchase_orders_csv(
        self,
        auth: AuthContext,
        *,
        start: datetime | None = None,
        end: datetime | None = None,
    ) -> str:
        """One row per purchase order line, matching `export_orders_csv`'s shape."""
        headers, rows = await self.export_purchase_orders_rows(
            auth, start=start, end=end
        )
        buffer = io.StringIO()
        writer = csv.writer(buffer)
        writer.writerow(headers)
        writer.writerows(rows)
        return buffer.getvalue()

    # --- report #4 extensions: cost movement / on-time / aging (SQL round) --

    async def cost_movement(
        self,
        auth: AuthContext,
        product_id: uuid.UUID,
        *,
        supplier_id: uuid.UUID | None = None,
        limit: int = 25,
    ) -> SupplierCostMovementResponse:
        store_id = auth.require_store_id()
        product = await self._products.get_for_store(product_id, store_id)
        if product is None:
            raise ProductNotFoundException()
        if supplier_id is not None:
            supplier = await self._suppliers.get_for_store(supplier_id, store_id)
            if supplier is None:
                raise SupplierNotFoundException()

        rows = await self._reports.cost_movement(
            store_id, product_id, supplier_id=supplier_id, limit=limit
        )
        return SupplierCostMovementResponse(
            product_id=product_id,
            points=[
                CostMovementPoint(
                    purchase_order_created_at=row.created_at,
                    po_number=row.po_number,
                    supplier_id=row.supplier_id,
                    supplier_name=row.supplier_name,
                    unit_cost=row.unit_cost,
                )
                for row in rows
            ],
        )

    async def on_time_delivery(
        self,
        auth: AuthContext,
        *,
        supplier_id: uuid.UUID | None = None,
        start: datetime | None = None,
        end: datetime | None = None,
    ) -> OnTimeDeliveryResponse:
        store_id = auth.require_store_id()
        if supplier_id is not None:
            supplier = await self._suppliers.get_for_store(supplier_id, store_id)
            if supplier is None:
                raise SupplierNotFoundException()

        row = await self._reports.on_time_delivery_rate(
            store_id, supplier_id=supplier_id, start=start, end=end
        )
        received = int(row.received_with_expectation or 0)
        on_time = int(row.on_time_count or 0)
        return OnTimeDeliveryResponse(
            received_with_expectation=received,
            on_time_count=on_time,
            on_time_rate=(
                (Decimal(on_time) / Decimal(received)).quantize(Decimal("0.0001"))
                if received
                else None
            ),
        )

    async def outstanding_aging(
        self, auth: AuthContext
    ) -> OutstandingAgingResponse:
        store_id = auth.require_store_id()
        today = datetime.now(timezone.utc).date()
        buckets = await self._reports.outstanding_aging_buckets(store_id, as_of=today)
        labels = {
            "current": "Current",
            "d1_30": "1-30 days",
            "d31_60": "31-60 days",
            "d61_90": "61-90 days",
            "d90_plus": "90+ days",
        }
        return OutstandingAgingResponse(
            currency=settings.default_currency,
            as_of=today,
            buckets=[
                AgingBucket(label=labels[key], amount=buckets[key]) for key in labels
            ],
        )
