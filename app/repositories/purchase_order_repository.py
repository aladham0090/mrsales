"""Purchase order data access.

The two operations that matter here are conditional single-statement updates,
never read-check-write:

* `add_payment_amount()` — claims payment headroom; the WHERE clause rejects an
  overpayment even if two payments race, with
  `ck_purchase_orders_paid_within_total` as the final line of defense;
* `add_received_quantity()` — the same shape for receiving, guarded by
  `ck_purchase_order_items_received_within_ordered`.
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import func, select, update
from sqlalchemy.orm import selectinload

from app.core.enums import PurchaseOrderPaymentStatus, PurchaseOrderStatus
from app.models.purchase_order import (
    PurchaseOrder,
    PurchaseOrderItem,
    PurchaseOrderPayment,
)
from app.repositories.base import BaseRepository, TenantRepository


class PurchaseOrderRepository(TenantRepository[PurchaseOrder]):
    model = PurchaseOrder

    async def get_for_store(
        self, purchase_order_id: uuid.UUID, store_id: uuid.UUID
    ) -> PurchaseOrder | None:
        stmt = (
            select(PurchaseOrder)
            .where(
                PurchaseOrder.id == purchase_order_id,
                PurchaseOrder.store_id == store_id,
            )
            .options(
                selectinload(PurchaseOrder.items),
                selectinload(PurchaseOrder.payments),
            )
        )
        return await self._first(stmt)

    async def list_for_store(
        self,
        store_id: uuid.UUID,
        *,
        limit: int = 50,
        offset: int = 0,
        status: PurchaseOrderStatus | None = None,
        payment_status: PurchaseOrderPaymentStatus | None = None,
        supplier_id: uuid.UUID | None = None,
    ) -> Sequence[PurchaseOrder]:
        stmt = select(PurchaseOrder).where(PurchaseOrder.store_id == store_id)
        stmt = self._apply_filters(stmt, status, payment_status, supplier_id)
        stmt = (
            stmt.options(selectinload(PurchaseOrder.items))
            .order_by(PurchaseOrder.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        return await self._all(stmt)

    async def count_for_store(
        self,
        store_id: uuid.UUID,
        *,
        status: PurchaseOrderStatus | None = None,
        payment_status: PurchaseOrderPaymentStatus | None = None,
        supplier_id: uuid.UUID | None = None,
    ) -> int:
        stmt = select(func.count()).select_from(PurchaseOrder).where(
            PurchaseOrder.store_id == store_id
        )
        stmt = self._apply_filters(stmt, status, payment_status, supplier_id)
        return await self._count(stmt)

    async def next_po_number(self, store_id: uuid.UUID) -> str:
        """Store-sequential human-facing number, e.g. PO-000042.

        Computed as MAX(existing)+1 inside the creating transaction; the
        `uq_purchase_orders_store_number` constraint plus a retry in the
        service is what actually makes it race-safe.
        """
        highest = await self._session.scalar(
            select(func.max(PurchaseOrder.po_number)).where(
                PurchaseOrder.store_id == store_id
            )
        )
        next_index = 1
        if highest and highest.startswith("PO-"):
            try:
                next_index = int(highest.removeprefix("PO-")) + 1
            except ValueError:  # pragma: no cover - defensive
                next_index = 1
        return f"PO-{next_index:06d}"

    async def add_payment_amount(
        self,
        purchase_order_id: uuid.UUID,
        store_id: uuid.UUID,
        amount: Decimal,
    ) -> bool:
        """Atomically claim payment headroom. False means it would overpay."""
        stmt = (
            update(PurchaseOrder)
            .where(
                PurchaseOrder.id == purchase_order_id,
                PurchaseOrder.store_id == store_id,
                PurchaseOrder.amount_paid + amount <= PurchaseOrder.total_cost,
            )
            .values(amount_paid=PurchaseOrder.amount_paid + amount)
        )
        result = await self._session.execute(stmt)
        return (result.rowcount or 0) == 1

    async def set_status(
        self,
        purchase_order_id: uuid.UUID,
        store_id: uuid.UUID,
        status: PurchaseOrderStatus,
        *,
        sent_at: datetime | None = None,
        received_at: datetime | None = None,
    ) -> int:
        values: dict = {"status": status}
        if sent_at is not None:
            values["sent_at"] = sent_at
        if received_at is not None:
            values["received_at"] = received_at
        return await self.update_for_store(purchase_order_id, store_id, values)

    async def set_payment_status(
        self,
        purchase_order_id: uuid.UUID,
        store_id: uuid.UUID,
        payment_status: PurchaseOrderPaymentStatus,
    ) -> int:
        return await self.update_for_store(
            purchase_order_id, store_id, {"payment_status": payment_status}
        )

    async def list_overdue(
        self, store_id: uuid.UUID, *, as_of: date
    ) -> Sequence[PurchaseOrder]:
        """Sent-or-received POs still owing money past their due date."""
        stmt = (
            select(PurchaseOrder)
            .where(
                PurchaseOrder.store_id == store_id,
                PurchaseOrder.due_date.is_not(None),
                PurchaseOrder.due_date < as_of,
                PurchaseOrder.remaining_amount > 0,
                PurchaseOrder.status != PurchaseOrderStatus.CANCELLED,
            )
            .order_by(PurchaseOrder.due_date)
        )
        return await self._all(stmt)

    @staticmethod
    def _apply_filters(
        stmt,
        status: PurchaseOrderStatus | None,
        payment_status: PurchaseOrderPaymentStatus | None,
        supplier_id: uuid.UUID | None,
    ):
        if status is not None:
            stmt = stmt.where(PurchaseOrder.status == status)
        if payment_status is not None:
            stmt = stmt.where(PurchaseOrder.payment_status == payment_status)
        if supplier_id is not None:
            stmt = stmt.where(PurchaseOrder.supplier_id == supplier_id)
        return stmt


class PurchaseOrderItemRepository(BaseRepository[PurchaseOrderItem]):
    """Items are reached through their purchase order, which carries the tenant.

    Not a `TenantRepository`: `purchase_order_items` has no `store_id`, so the
    tenant filter is a join on `purchase_orders`. Every method still takes
    `store_id` explicitly.
    """

    model = PurchaseOrderItem

    async def get_for_store(
        self, item_id: uuid.UUID, store_id: uuid.UUID
    ) -> PurchaseOrderItem | None:
        stmt = (
            select(PurchaseOrderItem)
            .join(
                PurchaseOrder, PurchaseOrder.id == PurchaseOrderItem.purchase_order_id
            )
            .where(PurchaseOrderItem.id == item_id, PurchaseOrder.store_id == store_id)
        )
        return await self._first(stmt)

    async def list_for_purchase_order(
        self, purchase_order_id: uuid.UUID, store_id: uuid.UUID
    ) -> Sequence[PurchaseOrderItem]:
        stmt = (
            select(PurchaseOrderItem)
            .join(
                PurchaseOrder, PurchaseOrder.id == PurchaseOrderItem.purchase_order_id
            )
            .where(
                PurchaseOrderItem.purchase_order_id == purchase_order_id,
                PurchaseOrder.store_id == store_id,
            )
        )
        return await self._all(stmt)

    async def add_received_quantity(
        self, item_id: uuid.UUID, store_id: uuid.UUID, quantity: Decimal
    ) -> bool:
        """Atomically record a receipt. False means it would over-receive."""
        stmt = (
            update(PurchaseOrderItem)
            .where(
                PurchaseOrderItem.id == item_id,
                PurchaseOrderItem.quantity_received + quantity
                <= PurchaseOrderItem.quantity_ordered,
                PurchaseOrderItem.purchase_order_id.in_(
                    select(PurchaseOrder.id).where(PurchaseOrder.store_id == store_id)
                ),
            )
            .values(
                quantity_received=PurchaseOrderItem.quantity_received + quantity
            )
        )
        result = await self._session.execute(stmt)
        return (result.rowcount or 0) == 1


class PurchaseOrderPaymentRepository(BaseRepository[PurchaseOrderPayment]):
    """The payment ledger. Append-only: no update or delete method here."""

    model = PurchaseOrderPayment

    def record(
        self,
        *,
        purchase_order_id: uuid.UUID,
        amount: Decimal,
        method: str | None,
        recorded_by_user_id: uuid.UUID | None,
        notes: str | None,
    ) -> PurchaseOrderPayment:
        payment = PurchaseOrderPayment(
            purchase_order_id=purchase_order_id,
            amount=amount,
            method=method,
            recorded_by_user_id=recorded_by_user_id,
            notes=notes,
        )
        self._session.add(payment)
        return payment

    async def list_for_purchase_order(
        self, purchase_order_id: uuid.UUID, store_id: uuid.UUID
    ) -> Sequence[PurchaseOrderPayment]:
        stmt = (
            select(PurchaseOrderPayment)
            .join(
                PurchaseOrder,
                PurchaseOrder.id == PurchaseOrderPayment.purchase_order_id,
            )
            .where(
                PurchaseOrderPayment.purchase_order_id == purchase_order_id,
                PurchaseOrder.store_id == store_id,
            )
            .order_by(PurchaseOrderPayment.paid_at.desc())
        )
        return await self._all(stmt)
