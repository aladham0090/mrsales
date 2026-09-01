"""PosShiftService — employee point-of-sale shifts (V1.0.0.5).

An employee opens a shift from the Create Order screen ((+) button), rings up
POS orders which get stamped with the shift id, then closes it ("End shift").
On close the report figures are frozen from the shift's POS orders so the
store owner has a per-shift record: start/end time, orders done, total,
cancelled, and who owned the shift.

Only the shift owner opens/closes their own shift. Reading a report needs
either `report:read` (managers/owners see every shift) or ownership of the
shift being read.
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from datetime import datetime, timezone
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.enums import AuditAction, ShiftStatus
from app.core.exceptions import (
    BusinessRuleException,
    ForbiddenException,
    NotFoundException,
)
from app.core.permissions import Permission
from app.core.security import AuthContext
from app.models.pos_shift import PosShift
from app.repositories.audit_repository import AuditRepository
from app.repositories.pos_shift_repository import PosShiftRepository
from app.repositories.user_repository import UserRepository
from app.schemas.pos_shift import (
    PosShiftOrderLine,
    PosShiftReportResponse,
    PosShiftResponse,
)


class PosShiftNotFoundException(NotFoundException):
    error_code = "POS_SHIFT_NOT_FOUND"
    default_message = "POS shift was not found"


class PosShiftService:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._shifts = PosShiftRepository(session)
        self._users = UserRepository(session)
        self._audit = AuditRepository(session)

    # --- open / close ---------------------------------------------------

    async def open(
        self, auth: AuthContext, *, ip_address: str | None = None
    ) -> PosShift:
        store_id = auth.require_store_id()
        user_id = auth.user_id

        existing = await self._shifts.current_open(store_id, user_id)
        if existing is not None:
            raise BusinessRuleException(
                "You already have an open shift",
                error_code="POS_SHIFT_ALREADY_OPEN",
                details={"shift_id": str(existing.id)},
            )

        shift = PosShift(
            store_id=store_id,
            employee_user_id=user_id,
            status=ShiftStatus.RUNNING,
            started_at=datetime.now(timezone.utc),
            orders_total=0,
            orders_completed=0,
            orders_voided=0,
            gross_sales=Decimal("0.00"),
            net_sales=Decimal("0.00"),
            currency="EGP",
        )
        # A SAVEPOINT around the insert: if a concurrent open won the race to
        # the partial-unique index, the flush fails but only this nested block
        # is rolled back — the caller's transaction (and any test fixture data
        # on the same session) is untouched. We never call `rollback()` here:
        # the service does not own the caller's session (same rule as
        # PosOrderService).
        try:
            async with self._session.begin_nested():
                self._session.add(shift)
                await self._session.flush()
        except IntegrityError as exc:
            raise BusinessRuleException(
                "You already have an open shift",
                error_code="POS_SHIFT_ALREADY_OPEN",
            ) from exc

        await self._audit.record(
            action=AuditAction.POS_SHIFT_OPENED,
            actor_user_id=user_id,
            store_id=store_id,
            entity_type="pos_shift",
            entity_id=shift.id,
            metadata={"started_at": shift.started_at.isoformat()},
            ip_address=ip_address,
        )
        await self._session.commit()
        await self._session.refresh(shift)
        return shift

    async def close(
        self,
        auth: AuthContext,
        shift_id: uuid.UUID,
        *,
        ip_address: str | None = None,
    ) -> PosShift:
        store_id = auth.require_store_id()
        shift = await self._shifts.get_for_store(shift_id, store_id)
        if shift is None:
            raise PosShiftNotFoundException()
        if shift.employee_user_id != auth.user_id:
            raise ForbiddenException(
                "You can only close your own shift",
                error_code="POS_SHIFT_NOT_OWNER",
            )
        if shift.status is not ShiftStatus.RUNNING:
            raise BusinessRuleException(
                "This shift is already closed",
                error_code="POS_SHIFT_NOT_RUNNING",
                details={"status": shift.status.value},
            )

        agg = await self._shifts.aggregate_orders(shift.id)
        gross = _money(agg["gross_sales"])
        net = _money(Decimal(agg["gross_sales"]) - Decimal(agg["voided_total"]))

        shift.status = ShiftStatus.ENDED
        shift.ended_at = datetime.now(timezone.utc)
        shift.orders_total = agg["orders_total"]
        shift.orders_completed = agg["orders_completed"]
        shift.orders_voided = agg["orders_voided"]
        shift.gross_sales = gross
        shift.net_sales = net
        await self._session.flush()

        await self._audit.record(
            action=AuditAction.POS_SHIFT_CLOSED,
            actor_user_id=auth.user_id,
            store_id=store_id,
            entity_type="pos_shift",
            entity_id=shift.id,
            metadata={
                "ended_at": shift.ended_at.isoformat(),
                "orders_total": shift.orders_total,
                "orders_completed": shift.orders_completed,
                "orders_voided": shift.orders_voided,
                "net_sales": str(shift.net_sales),
            },
            ip_address=ip_address,
        )
        await self._session.commit()
        await self._session.refresh(shift)
        return shift

    # --- reads ---------------------------------------------------------

    async def current(self, auth: AuthContext) -> PosShift | None:
        store_id = auth.require_store_id()
        return await self._shifts.current_open(store_id, auth.user_id)

    async def report(
        self, auth: AuthContext, shift_id: uuid.UUID
    ) -> PosShiftReportResponse:
        store_id = auth.require_store_id()
        shift = await self._shifts.get_for_store(shift_id, store_id)
        if shift is None:
            raise PosShiftNotFoundException()

        may_read_any = auth.has_permission(Permission.REPORT_READ)
        if not may_read_any and shift.employee_user_id != auth.user_id:
            raise ForbiddenException(
                "You can only view your own shift report",
                error_code="POS_SHIFT_REPORT_FORBIDDEN",
            )

        orders = await self._shifts.orders_for_shift(shift.id)
        employee_name = None
        if shift.employee_user_id is not None:
            user = await self._users.get(shift.employee_user_id)
            employee_name = user.email if user is not None else None

        # A RUNNING shift has no frozen snapshot yet — compute live so the
        # owner can watch progress mid-shift.
        shift_view = PosShiftResponse.model_validate(shift)
        if shift.status is ShiftStatus.RUNNING:
            agg = await self._shifts.aggregate_orders(shift.id)
            shift_view = shift_view.model_copy(
                update={
                    "orders_total": agg["orders_total"],
                    "orders_completed": agg["orders_completed"],
                    "orders_voided": agg["orders_voided"],
                    "gross_sales": _money(agg["gross_sales"]),
                    "net_sales": _money(
                        Decimal(agg["gross_sales"])
                        - Decimal(agg["voided_total"])
                    ),
                }
            )

        return PosShiftReportResponse(
            shift=shift_view,
            employee_name=employee_name,
            orders=[
                PosShiftOrderLine(
                    id=o.id,
                    receipt_number=o.receipt_number,
                    status=o.status,
                    payment_method=o.payment_method,
                    total=o.total,
                    created_at=o.created_at,
                )
                for o in orders
            ],
        )

    async def list_for_store(
        self,
        auth: AuthContext,
        *,
        limit: int = 50,
        offset: int = 0,
        status: ShiftStatus | None = None,
        employee_user_id: uuid.UUID | None = None,
    ) -> tuple[Sequence[PosShift], int]:
        store_id = auth.require_store_id()
        rows = await self._shifts.list_for_store_filtered(
            store_id,
            limit=limit,
            offset=offset,
            status=status,
            employee_user_id=employee_user_id,
        )
        total = await self._shifts.count_for_store_filtered(
            store_id, status=status, employee_user_id=employee_user_id
        )
        return rows, total


def _money(value) -> Decimal:
    return Decimal(value or 0).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )
