"""Employee POS shift data access (V1.0.0.5)."""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from datetime import datetime

from sqlalchemy import func, select

from app.core.enums import PosOrderStatus, ShiftStatus
from app.models.pos_order import PosOrder
from app.models.pos_shift import PosShift
from app.repositories.base import TenantRepository


class PosShiftRepository(TenantRepository[PosShift]):
    model = PosShift

    async def current_open(
        self, store_id: uuid.UUID, employee_user_id: uuid.UUID
    ) -> PosShift | None:
        """The caller's own RUNNING shift, if any."""
        stmt = select(PosShift).where(
            PosShift.store_id == store_id,
            PosShift.employee_user_id == employee_user_id,
            PosShift.status == ShiftStatus.RUNNING,
        )
        return await self._first(stmt)

    async def list_for_store_filtered(
        self,
        store_id: uuid.UUID,
        *,
        limit: int = 50,
        offset: int = 0,
        status: ShiftStatus | None = None,
        employee_user_id: uuid.UUID | None = None,
    ) -> Sequence[PosShift]:
        stmt = select(PosShift).where(PosShift.store_id == store_id)
        if status is not None:
            stmt = stmt.where(PosShift.status == status)
        if employee_user_id is not None:
            stmt = stmt.where(PosShift.employee_user_id == employee_user_id)
        stmt = (
            stmt.order_by(PosShift.started_at.desc()).limit(limit).offset(offset)
        )
        return await self._all(stmt)

    async def ended_shifts_in_window(
        self,
        store_id: uuid.UUID,
        employee_user_id: uuid.UUID,
        *,
        start: datetime,
        end: datetime,
    ) -> Sequence[PosShift]:
        """Closed shifts for one employee whose `started_at` falls in
        `[start, end)` — the raw hours HrService sums for overtime."""
        stmt = select(PosShift).where(
            PosShift.store_id == store_id,
            PosShift.employee_user_id == employee_user_id,
            PosShift.status == ShiftStatus.ENDED,
            PosShift.started_at >= start,
            PosShift.started_at < end,
        )
        return await self._all(stmt)

    async def count_for_store_filtered(
        self,
        store_id: uuid.UUID,
        *,
        status: ShiftStatus | None = None,
        employee_user_id: uuid.UUID | None = None,
    ) -> int:
        stmt = (
            select(func.count())
            .select_from(PosShift)
            .where(PosShift.store_id == store_id)
        )
        if status is not None:
            stmt = stmt.where(PosShift.status == status)
        if employee_user_id is not None:
            stmt = stmt.where(PosShift.employee_user_id == employee_user_id)
        return await self._count(stmt)

    async def aggregate_orders(self, shift_id: uuid.UUID) -> dict:
        """COMPLETED / VOIDED counts and totals for the POS orders stamped
        with this shift. PENDING (card) orders count toward `orders_total`
        only.
        """
        total = await self._session.scalar(
            select(func.count()).select_from(PosOrder).where(
                PosOrder.shift_id == shift_id
            )
        )
        completed = await self._session.scalar(
            select(func.count()).select_from(PosOrder).where(
                PosOrder.shift_id == shift_id,
                PosOrder.status == PosOrderStatus.COMPLETED,
            )
        )
        voided = await self._session.scalar(
            select(func.count()).select_from(PosOrder).where(
                PosOrder.shift_id == shift_id,
                PosOrder.status == PosOrderStatus.VOIDED,
            )
        )
        gross = await self._session.scalar(
            select(func.coalesce(func.sum(PosOrder.total), 0)).where(
                PosOrder.shift_id == shift_id,
                PosOrder.status == PosOrderStatus.COMPLETED,
            )
        )
        voided_total = await self._session.scalar(
            select(func.coalesce(func.sum(PosOrder.total), 0)).where(
                PosOrder.shift_id == shift_id,
                PosOrder.status == PosOrderStatus.VOIDED,
            )
        )
        return {
            "orders_total": int(total or 0),
            "orders_completed": int(completed or 0),
            "orders_voided": int(voided or 0),
            "gross_sales": gross or 0,
            "voided_total": voided_total or 0,
        }

    async def orders_for_shift(
        self, shift_id: uuid.UUID
    ) -> Sequence[PosOrder]:
        stmt = (
            select(PosOrder)
            .where(PosOrder.shift_id == shift_id)
            .order_by(PosOrder.created_at.asc())
        )
        return await self._all(stmt)
