"""POS order + store cash-movement data access (V1.0.0.4)."""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from datetime import datetime

from sqlalchemy import case, func, select
from sqlalchemy.orm import selectinload

from app.core.enums import CashMovementDirection, PosOrderStatus
from app.models.pos_order import PosOrder, PosOrderItem
from app.models.store_cash_movement import StoreCashMovement
from app.repositories.base import TenantRepository


class PosOrderRepository(TenantRepository[PosOrder]):
    model = PosOrder

    async def get_by_idempotency_key(
        self, store_id: uuid.UUID, key: str
    ) -> PosOrder | None:
        stmt = (
            select(PosOrder)
            .where(
                PosOrder.store_id == store_id,
                PosOrder.idempotency_key == key,
            )
            .options(selectinload(PosOrder.items))
        )
        return await self._first(stmt)

    async def get_for_store_loaded(
        self, pos_order_id: uuid.UUID, store_id: uuid.UUID
    ) -> PosOrder | None:
        stmt = (
            select(PosOrder)
            .where(PosOrder.id == pos_order_id, PosOrder.store_id == store_id)
            .options(selectinload(PosOrder.items))
        )
        return await self._first(stmt)

    async def list_for_store_loaded(
        self,
        store_id: uuid.UUID,
        *,
        limit: int = 50,
        offset: int = 0,
        status: PosOrderStatus | None = None,
    ) -> Sequence[PosOrder]:
        stmt = select(PosOrder).where(PosOrder.store_id == store_id)
        if status is not None:
            stmt = stmt.where(PosOrder.status == status)
        stmt = (
            stmt.options(selectinload(PosOrder.items))
            .order_by(PosOrder.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        return await self._all(stmt)

    async def count_for_store_filtered(
        self, store_id: uuid.UUID, *, status: PosOrderStatus | None = None
    ) -> int:
        stmt = (
            select(func.count()).select_from(PosOrder).where(PosOrder.store_id == store_id)
        )
        if status is not None:
            stmt = stmt.where(PosOrder.status == status)
        return await self._count(stmt)

    async def next_receipt_number(self, store_id: uuid.UUID) -> int:
        """Next per-store receipt number. Called inside the completion
        transaction; the `uq_pos_orders_store_receipt_number` constraint is
        the real guard against a concurrent duplicate."""
        current = await self._session.scalar(
            select(func.coalesce(func.max(PosOrder.receipt_number), 0)).where(
                PosOrder.store_id == store_id
            )
        )
        return int(current or 0) + 1

    async def count_completed_since(
        self, store_id: uuid.UUID, since: datetime
    ) -> int:
        stmt = (
            select(func.count())
            .select_from(PosOrder)
            .where(
                PosOrder.store_id == store_id,
                PosOrder.status == PosOrderStatus.COMPLETED,
                PosOrder.completed_at >= since,
            )
        )
        return await self._count(stmt)

    async def total_completed_since(
        self, store_id: uuid.UUID, since: datetime
    ):
        return await self._session.scalar(
            select(func.coalesce(func.sum(PosOrder.total), 0)).where(
                PosOrder.store_id == store_id,
                PosOrder.status == PosOrderStatus.COMPLETED,
                PosOrder.completed_at >= since,
            )
        )

    async def window_summary(
        self,
        store_id: uuid.UUID,
        *,
        start: datetime | None = None,
        end: datetime | None = None,
    ) -> dict:
        """COMPLETED count+revenue and VOIDED count+total for POS orders
        created in [start, end). Used by the store sales dashboard
        (V1.0.0.5). `end` is exclusive, matching the online-order reports."""

        def _scoped(status: PosOrderStatus):
            stmt = select(
                func.count().label("n"),
                func.coalesce(func.sum(PosOrder.total), 0).label("amount"),
            ).where(
                PosOrder.store_id == store_id,
                PosOrder.status == status,
            )
            if start is not None:
                stmt = stmt.where(PosOrder.created_at >= start)
            if end is not None:
                stmt = stmt.where(PosOrder.created_at < end)
            return stmt

        completed = (
            await self._session.execute(_scoped(PosOrderStatus.COMPLETED))
        ).one()
        voided = (
            await self._session.execute(_scoped(PosOrderStatus.VOIDED))
        ).one()
        currency = await self._session.scalar(
            select(PosOrder.currency)
            .where(PosOrder.store_id == store_id)
            .order_by(PosOrder.created_at.desc())
            .limit(1)
        )
        return {
            "order_count": int(completed.n or 0),
            "revenue": completed.amount or 0,
            "voided_count": int(voided.n or 0),
            "voided_total": voided.amount or 0,
            "currency": currency,
        }


class StoreCashMovementRepository(TenantRepository[StoreCashMovement]):
    model = StoreCashMovement

    async def pool_balance(self, store_id: uuid.UUID):
        """SUM(signed amount) over the ledger — the store's cash pool."""
        signed = case(
            (
                StoreCashMovement.direction == CashMovementDirection.IN,
                StoreCashMovement.amount,
            ),
            else_=-StoreCashMovement.amount,
        )
        return await self._session.scalar(
            select(func.coalesce(func.sum(signed), 0)).where(
                StoreCashMovement.store_id == store_id
            )
        )
