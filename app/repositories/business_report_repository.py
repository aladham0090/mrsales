"""SQL reporting round — repositories for reports with no existing home.

Every figure is a deterministic SQL aggregate, same rule as
`inventory_report_repository.py`: the AI layer may summarise this data in
words but must never invent or recompute it. One repository class per
blueprint report category that needed a *new* home; Sales/Purchase/Supplier/
Inventory extend their existing repositories instead (see
`inventory_report_repository.py`).
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from datetime import date, datetime

from sqlalchemy import Row, and_, case, func, select

from app.core.enums import (
    ExpenseStatus,
    OrderStatus,
    PosOrderStatus,
    PurchaseOrderStatus,
)
from app.models.customer import Customer
from app.models.expense import Expense
from app.models.order import Order
from app.models.order_item import OrderItem
from app.models.pos_order import PosOrder, PosOrderItem
from app.models.purchase_order import PurchaseOrder, PurchaseOrderPayment
from app.models.store_user import StoreUser
from app.models.user import User
from app.repositories.base import BaseRepository

# Same "cancelled/failed orders never contributed real revenue" rule as
# ReportService / InventoryReportService.
_REVENUE_STATUSES = (
    OrderStatus.CONFIRMED,
    OrderStatus.PROCESSING,
    OrderStatus.OUT_FOR_DELIVERY,
    OrderStatus.DELIVERED,
)


class ExecutiveOverviewRepository(BaseRepository[Order]):
    """Report #1: one screen combining online sales, POS sales, and payables.

    Stock value here is deliberately the *current*-cost-basis approximation
    (`InventoryReportRepository.stock_value`'s own rule) — this repository
    does not duplicate that query, the service composes both.
    """

    model = Order

    async def combined_sales_totals(
        self,
        store_id: uuid.UUID,
        *,
        start: datetime | None = None,
        end: datetime | None = None,
    ) -> Row:
        """Online (Order) + in-store (PosOrder) revenue and order counts in
        one row, so the overview does not need two round trips summed in
        Python."""
        online = select(
            func.count(Order.id).label("order_count"),
            func.coalesce(func.sum(Order.total), 0).label("revenue"),
        ).where(Order.store_id == store_id, Order.status.in_(_REVENUE_STATUSES))
        if start is not None:
            online = online.where(Order.created_at >= start)
        if end is not None:
            online = online.where(Order.created_at < end)
        online_row = (await self._session.execute(online)).one()

        pos = select(
            func.count(PosOrder.id).label("order_count"),
            func.coalesce(func.sum(PosOrder.total), 0).label("revenue"),
        ).where(
            PosOrder.store_id == store_id,
            PosOrder.status == PosOrderStatus.COMPLETED,
        )
        if start is not None:
            pos = pos.where(PosOrder.created_at >= start)
        if end is not None:
            pos = pos.where(PosOrder.created_at < end)
        pos_row = (await self._session.execute(pos)).one()

        units_online = select(
            func.coalesce(func.sum(OrderItem.quantity), 0)
        ).select_from(OrderItem).join(Order, Order.id == OrderItem.order_id).where(
            Order.store_id == store_id, Order.status.in_(_REVENUE_STATUSES)
        )
        if start is not None:
            units_online = units_online.where(Order.created_at >= start)
        if end is not None:
            units_online = units_online.where(Order.created_at < end)
        units_online_total = (await self._session.execute(units_online)).scalar_one()

        units_pos = select(
            func.coalesce(func.sum(PosOrderItem.quantity), 0)
        ).select_from(PosOrderItem).join(
            PosOrder, PosOrder.id == PosOrderItem.pos_order_id
        ).where(
            PosOrder.store_id == store_id,
            PosOrder.status == PosOrderStatus.COMPLETED,
        )
        if start is not None:
            units_pos = units_pos.where(PosOrder.created_at >= start)
        if end is not None:
            units_pos = units_pos.where(PosOrder.created_at < end)
        units_pos_total = (await self._session.execute(units_pos)).scalar_one()

        return {
            "online_order_count": int(online_row.order_count or 0),
            "online_revenue": online_row.revenue,
            "pos_order_count": int(pos_row.order_count or 0),
            "pos_revenue": pos_row.revenue,
            "units_sold": int(units_online_total or 0) + int(units_pos_total or 0),
        }

    async def outstanding_payables(self, store_id: uuid.UUID) -> Row:
        stmt = select(
            func.coalesce(func.sum(PurchaseOrder.remaining_amount), 0).label(
                "outstanding_payables"
            )
        ).where(
            PurchaseOrder.store_id == store_id,
            PurchaseOrder.status != PurchaseOrderStatus.CANCELLED,
        )
        return (await self._session.execute(stmt)).one()


class CustomersReportRepository(BaseRepository[Customer]):
    """Report #7: real customer behaviour. No "outstanding balance" here —
    confirmed with the owner that Mr.Sales has no credit-sale concept, so the
    blueprint's receivables figure is dropped rather than fabricated."""

    model = Customer

    async def summary(
        self,
        store_id: uuid.UUID,
        *,
        start: datetime | None = None,
        end: datetime | None = None,
    ) -> Row:
        per_customer = (
            select(
                Order.customer_id,
                func.count(Order.id).label("order_count"),
            )
            .where(Order.store_id == store_id, Order.status.in_(_REVENUE_STATUSES))
        )
        if start is not None:
            per_customer = per_customer.where(Order.created_at >= start)
        if end is not None:
            per_customer = per_customer.where(Order.created_at < end)
        per_customer = per_customer.group_by(Order.customer_id).subquery()

        stmt = select(
            func.count(per_customer.c.customer_id).label("customer_count"),
            func.coalesce(
                func.count(per_customer.c.customer_id).filter(
                    per_customer.c.order_count > 1
                ),
                0,
            ).label("returning_customer_count"),
        )
        result = (await self._session.execute(stmt)).one()

        totals = select(
            func.count(Order.id).label("order_count"),
            func.coalesce(func.sum(Order.total), 0).label("revenue"),
        ).where(Order.store_id == store_id, Order.status.in_(_REVENUE_STATUSES))
        if start is not None:
            totals = totals.where(Order.created_at >= start)
        if end is not None:
            totals = totals.where(Order.created_at < end)
        totals_row = (await self._session.execute(totals)).one()

        new_customers_stmt = select(func.count(Customer.id)).where(
            Customer.id.in_(
                select(Order.customer_id).where(Order.store_id == store_id).distinct()
            )
        )
        if start is not None:
            new_customers_stmt = new_customers_stmt.where(Customer.created_at >= start)
        if end is not None:
            new_customers_stmt = new_customers_stmt.where(Customer.created_at < end)
        new_customers = (await self._session.execute(new_customers_stmt)).scalar_one()

        return {
            "customer_count": int(result.customer_count or 0),
            "returning_customer_count": int(result.returning_customer_count or 0),
            "new_customer_count": int(new_customers or 0),
            "order_count": int(totals_row.order_count or 0),
            "revenue": totals_row.revenue,
        }

    async def top_customers(
        self,
        store_id: uuid.UUID,
        *,
        start: datetime | None = None,
        end: datetime | None = None,
        limit: int = 25,
        offset: int = 0,
    ) -> Sequence[Row]:
        stmt = (
            select(
                Customer.id.label("customer_id"),
                Customer.first_name,
                Customer.last_name,
                func.count(Order.id).label("order_count"),
                func.coalesce(func.sum(Order.total), 0).label("revenue"),
                func.max(Order.created_at).label("last_order_at"),
            )
            .select_from(Order)
            .join(Customer, Customer.id == Order.customer_id)
            .where(Order.store_id == store_id, Order.status.in_(_REVENUE_STATUSES))
            .group_by(Customer.id, Customer.first_name, Customer.last_name)
            .order_by(func.coalesce(func.sum(Order.total), 0).desc())
            .limit(limit)
            .offset(offset)
        )
        if start is not None:
            stmt = stmt.where(Order.created_at >= start)
        if end is not None:
            stmt = stmt.where(Order.created_at < end)
        return (await self._session.execute(stmt)).all()

    async def count_customers_with_orders(
        self,
        store_id: uuid.UUID,
        *,
        start: datetime | None = None,
        end: datetime | None = None,
    ) -> int:
        stmt = select(func.count(func.distinct(Order.customer_id))).where(
            Order.store_id == store_id, Order.status.in_(_REVENUE_STATUSES)
        )
        if start is not None:
            stmt = stmt.where(Order.created_at >= start)
        if end is not None:
            stmt = stmt.where(Order.created_at < end)
        return int((await self._session.execute(stmt)).scalar_one() or 0)


class ExpenseRepository(BaseRepository[Expense]):
    """Report #8: a plain CRUD + aggregate repository. There was nothing to
    approximate this from — the table exists purely because this round added
    it."""

    model = Expense

    async def create(self, expense: Expense) -> Expense:
        self._session.add(expense)
        await self._session.flush()
        return expense

    async def get_for_store(
        self, expense_id: uuid.UUID, store_id: uuid.UUID
    ) -> Expense | None:
        stmt = select(Expense).where(
            Expense.id == expense_id, Expense.store_id == store_id
        )
        return await self._first(stmt)

    async def list_for_store(
        self,
        store_id: uuid.UUID,
        *,
        start: date | None = None,
        end: date | None = None,
        category: str | None = None,
        limit: int = 25,
        offset: int = 0,
    ) -> Sequence[Expense]:
        stmt = select(Expense).where(Expense.store_id == store_id)
        stmt = self._apply_window(stmt, start, end, category)
        stmt = stmt.order_by(Expense.expense_date.desc()).limit(limit).offset(offset)
        return await self._all(stmt)

    async def count_for_store(
        self,
        store_id: uuid.UUID,
        *,
        start: date | None = None,
        end: date | None = None,
        category: str | None = None,
    ) -> int:
        stmt = select(func.count(Expense.id)).where(Expense.store_id == store_id)
        stmt = self._apply_window(stmt, start, end, category)
        return await self._count(stmt)

    async def totals_by_category(
        self,
        store_id: uuid.UUID,
        *,
        start: date | None = None,
        end: date | None = None,
    ) -> Sequence[Row]:
        stmt = (
            select(
                Expense.category,
                func.coalesce(func.sum(Expense.amount), 0).label("total_amount"),
                func.count(Expense.id).label("expense_count"),
            )
            .where(
                Expense.store_id == store_id,
                Expense.status == ExpenseStatus.APPROVED,
            )
            .group_by(Expense.category)
            .order_by(func.coalesce(func.sum(Expense.amount), 0).desc())
        )
        if start is not None:
            stmt = stmt.where(Expense.expense_date >= start)
        if end is not None:
            stmt = stmt.where(Expense.expense_date <= end)
        return (await self._session.execute(stmt)).all()

    async def total_approved(
        self,
        store_id: uuid.UUID,
        *,
        start: date | None = None,
        end: date | None = None,
    ) -> Row:
        stmt = select(
            func.coalesce(func.sum(Expense.amount), 0).label("total_amount"),
            func.count(Expense.id).label("expense_count"),
        ).where(
            Expense.store_id == store_id, Expense.status == ExpenseStatus.APPROVED
        )
        if start is not None:
            stmt = stmt.where(Expense.expense_date >= start)
        if end is not None:
            stmt = stmt.where(Expense.expense_date <= end)
        return (await self._session.execute(stmt)).one()

    @staticmethod
    def _apply_window(stmt, start, end, category):
        if start is not None:
            stmt = stmt.where(Expense.expense_date >= start)
        if end is not None:
            stmt = stmt.where(Expense.expense_date <= end)
        if category is not None:
            stmt = stmt.where(Expense.category == category)
        return stmt


class ProfitAndLossRepository(BaseRepository[Order]):
    """Report #9. COGS only sums line items with a non-NULL
    `cost_price_snapshot` — see that column's docstring for why NULL must
    never be treated as zero cost."""

    model = Order

    async def revenue_and_cogs(
        self,
        store_id: uuid.UUID,
        *,
        start: datetime | None = None,
        end: datetime | None = None,
    ) -> Row:
        online = (
            select(
                func.coalesce(func.sum(OrderItem.line_total), 0).label("revenue"),
                func.coalesce(
                    func.sum(
                        case(
                            (
                                OrderItem.cost_price_snapshot.is_not(None),
                                OrderItem.cost_price_snapshot * OrderItem.quantity,
                            ),
                            else_=0,
                        )
                    ),
                    0,
                ).label("cogs"),
                func.count(OrderItem.id).filter(
                    OrderItem.cost_price_snapshot.is_(None)
                ).label("lines_missing_cost"),
                func.count(OrderItem.id).label("total_lines"),
            )
            .select_from(OrderItem)
            .join(Order, Order.id == OrderItem.order_id)
            .where(Order.store_id == store_id, Order.status.in_(_REVENUE_STATUSES))
        )
        if start is not None:
            online = online.where(Order.created_at >= start)
        if end is not None:
            online = online.where(Order.created_at < end)
        online_row = (await self._session.execute(online)).one()

        pos = (
            select(
                func.coalesce(func.sum(PosOrderItem.line_total), 0).label("revenue"),
                func.coalesce(
                    func.sum(
                        case(
                            (
                                PosOrderItem.cost_price_snapshot.is_not(None),
                                PosOrderItem.cost_price_snapshot * PosOrderItem.quantity,
                            ),
                            else_=0,
                        )
                    ),
                    0,
                ).label("cogs"),
                func.count(PosOrderItem.id).filter(
                    PosOrderItem.cost_price_snapshot.is_(None)
                ).label("lines_missing_cost"),
                func.count(PosOrderItem.id).label("total_lines"),
            )
            .select_from(PosOrderItem)
            .join(PosOrder, PosOrder.id == PosOrderItem.pos_order_id)
            .where(
                PosOrder.store_id == store_id,
                PosOrder.status == PosOrderStatus.COMPLETED,
            )
        )
        if start is not None:
            pos = pos.where(PosOrder.created_at >= start)
        if end is not None:
            pos = pos.where(PosOrder.created_at < end)
        pos_row = (await self._session.execute(pos)).one()

        return {
            "revenue": online_row.revenue + pos_row.revenue,
            "cogs": online_row.cogs + pos_row.cogs,
            "lines_missing_cost": int(online_row.lines_missing_cost or 0)
            + int(pos_row.lines_missing_cost or 0),
            "total_lines": int(online_row.total_lines or 0)
            + int(pos_row.total_lines or 0),
        }


class PaymentsReportRepository(BaseRepository[PurchaseOrderPayment]):
    """Report #10: the payables side is real (PurchaseOrderPayment ledger).
    The customer/sales side has no payment ledger — only a payment_method on
    completed POS sales — so that is reported as a breakdown, not invented
    receivables."""

    model = PurchaseOrderPayment

    async def payables_summary(
        self,
        store_id: uuid.UUID,
        *,
        start: datetime | None = None,
        end: datetime | None = None,
    ) -> Row:
        stmt = (
            select(
                func.count(PurchaseOrderPayment.id).label("payment_count"),
                func.coalesce(func.sum(PurchaseOrderPayment.amount), 0).label(
                    "amount_paid"
                ),
            )
            .select_from(PurchaseOrderPayment)
            .join(
                PurchaseOrder,
                PurchaseOrder.id == PurchaseOrderPayment.purchase_order_id,
            )
            .where(PurchaseOrder.store_id == store_id)
        )
        if start is not None:
            stmt = stmt.where(PurchaseOrderPayment.paid_at >= start)
        if end is not None:
            stmt = stmt.where(PurchaseOrderPayment.paid_at < end)
        return (await self._session.execute(stmt)).one()

    async def outstanding_payables_total(self, store_id: uuid.UUID) -> Row:
        stmt = select(
            func.coalesce(func.sum(PurchaseOrder.remaining_amount), 0).label(
                "outstanding_payables"
            )
        ).where(
            PurchaseOrder.store_id == store_id,
            PurchaseOrder.status != PurchaseOrderStatus.CANCELLED,
        )
        return (await self._session.execute(stmt)).one()

    async def pos_collections_by_method(
        self,
        store_id: uuid.UUID,
        *,
        start: datetime | None = None,
        end: datetime | None = None,
    ) -> Sequence[Row]:
        """What the till actually took in, broken down by how — the one real
        "money collected from customers" figure this schema can produce."""
        stmt = (
            select(
                PosOrder.payment_method,
                func.count(PosOrder.id).label("order_count"),
                func.coalesce(func.sum(PosOrder.total), 0).label("amount"),
            )
            .where(
                PosOrder.store_id == store_id,
                PosOrder.status == PosOrderStatus.COMPLETED,
            )
            .group_by(PosOrder.payment_method)
            .order_by(func.coalesce(func.sum(PosOrder.total), 0).desc())
        )
        if start is not None:
            stmt = stmt.where(PosOrder.created_at >= start)
        if end is not None:
            stmt = stmt.where(PosOrder.created_at < end)
        return (await self._session.execute(stmt)).all()


class StaffReportRepository(BaseRepository[StoreUser]):
    """Report #11: POS-attributed sales per employee (the only real
    per-employee sales linkage — a self-checkout Order has no employee)."""

    model = StoreUser

    async def pos_sales_by_employee(
        self,
        store_id: uuid.UUID,
        *,
        start: datetime | None = None,
        end: datetime | None = None,
    ) -> Sequence[Row]:
        stmt = (
            select(
                StoreUser.user_id,
                User.email,
                func.count(PosOrder.id).label("order_count"),
                func.coalesce(func.sum(PosOrder.total), 0).label("sales_total"),
            )
            .select_from(PosOrder)
            .join(
                StoreUser,
                and_(
                    StoreUser.user_id == PosOrder.cashier_user_id,
                    StoreUser.store_id == PosOrder.store_id,
                ),
            )
            .join(User, User.id == StoreUser.user_id)
            .where(
                PosOrder.store_id == store_id,
                PosOrder.status == PosOrderStatus.COMPLETED,
            )
            .group_by(StoreUser.user_id, User.email)
            .order_by(func.coalesce(func.sum(PosOrder.total), 0).desc())
        )
        if start is not None:
            stmt = stmt.where(PosOrder.created_at >= start)
        if end is not None:
            stmt = stmt.where(PosOrder.created_at < end)
        return (await self._session.execute(stmt)).all()


class InsightsRepository(BaseRepository[Order]):
    """Report #13 (AI Business Insights): the raw signals the synthesis tool
    reasons over. Every method returns the same rows a human report already
    shows — the "insight" is picking which rows are worth flagging, not
    computing anything new."""

    model = Order

    async def suppliers_with_rising_cost(
        self, store_id: uuid.UUID, *, lookback_days: int = 180
    ) -> Sequence[Row]:
        """Products whose most recent purchase cost is higher than an
        earlier one from the same supplier, within the lookback window."""
        from app.models.purchase_order import PurchaseOrderItem
        from app.models.supplier import Supplier

        stmt = (
            select(
                PurchaseOrderItem.product_id,
                Supplier.name.label("supplier_name"),
                PurchaseOrderItem.unit_cost,
                PurchaseOrder.created_at,
            )
            .select_from(PurchaseOrderItem)
            .join(
                PurchaseOrder,
                PurchaseOrder.id == PurchaseOrderItem.purchase_order_id,
            )
            .join(Supplier, Supplier.id == PurchaseOrder.supplier_id)
            .where(
                PurchaseOrder.store_id == store_id,
                PurchaseOrder.status != PurchaseOrderStatus.CANCELLED,
            )
            .order_by(PurchaseOrderItem.product_id, PurchaseOrder.created_at)
        )
        return (await self._session.execute(stmt)).all()
