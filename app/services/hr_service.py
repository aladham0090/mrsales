"""HrService — salaries, overtime, and payroll lookups (V1.0.0.7 round 2,
Enhance.txt item 8).

Design notes:

- The owner enters ONE figure (monthly, daily, or hourly); `set_salary`
  normalises all three onto the row so a lookup never has to convert on the
  fly. Conversion is a fixed, documented ratio
  (`settings.hr_working_days_per_month`, `settings.hr_standard_hours_per_shift`)
  - not a promise that an employee actually worked that many days/hours,
  only the constant used to translate one figure the owner typed into the
  other two.

- Overtime has two sources that add together for a payout: shift-derived
  hours (`PosShift.started_at`/`ended_at` beyond
  `settings.hr_overtime_threshold_hours` per shift) and manager-entered
  `StoreUser.manual_overtime_hours` for anything the shift log can't see.
  `compute_payout` resets `manual_overtime_hours` to 0 after including it in
  a payout, the same "snapshot then reset" idiom `PosShift` itself uses for
  its own report snapshot — so a figure is never paid out twice.
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.enums import AuditAction, SalaryBasis
from app.core.security import AuthContext
from app.models.store_user import StoreUser
from app.repositories.audit_repository import AuditRepository
from app.repositories.pos_shift_repository import PosShiftRepository
from app.repositories.store_repository import StoreUserRepository
from app.schemas.hr import PayoutResponse, SalaryUpdateRequest
from app.services.store_service import StoreUserNotFoundException

_ZERO = Decimal("0")


class HrService:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._store_users = StoreUserRepository(session)
        self._shifts = PosShiftRepository(session)
        self._audit = AuditRepository(session)

    async def list_employees(
        self, auth: AuthContext, *, limit: int = 50, offset: int = 0
    ) -> Sequence[StoreUser]:
        return await self._store_users.list_for_store(
            auth.require_store_id(), limit=limit, offset=offset
        )

    async def get_employee(
        self, auth: AuthContext, store_user_id: uuid.UUID
    ) -> StoreUser:
        membership = await self._store_users.get_for_store(
            store_user_id, auth.require_store_id()
        )
        if membership is None:
            raise StoreUserNotFoundException()
        return membership

    async def set_salary(
        self,
        auth: AuthContext,
        store_user_id: uuid.UUID,
        payload: SalaryUpdateRequest,
        *,
        ip_address: str | None = None,
    ) -> StoreUser:
        membership = await self.get_employee(auth, store_user_id)
        monthly, daily, hourly = _normalise_rates(payload.salary_basis, payload.amount)
        await self._store_users.update_fields(
            membership,
            {
                "salary_basis": payload.salary_basis,
                "monthly_salary": monthly,
                "daily_salary": daily,
                "hourly_salary": hourly,
            },
        )
        await self._audit.record(
            action=AuditAction.EMPLOYEE_SALARY_SET,
            actor_user_id=auth.user_id,
            store_id=auth.require_store_id(),
            entity_type="store_user",
            entity_id=membership.id,
            metadata={
                "salary_basis": payload.salary_basis.value,
                "amount": str(payload.amount),
            },
            ip_address=ip_address,
        )
        await self._session.commit()
        return membership

    async def set_manual_overtime(
        self,
        auth: AuthContext,
        store_user_id: uuid.UUID,
        hours: Decimal,
        *,
        ip_address: str | None = None,
    ) -> StoreUser:
        membership = await self.get_employee(auth, store_user_id)
        await self._store_users.update_fields(
            membership, {"manual_overtime_hours": hours}
        )
        await self._audit.record(
            action=AuditAction.EMPLOYEE_OVERTIME_RECORDED,
            actor_user_id=auth.user_id,
            store_id=auth.require_store_id(),
            entity_type="store_user",
            entity_id=membership.id,
            metadata={"manual_overtime_hours": str(hours)},
            ip_address=ip_address,
        )
        await self._session.commit()
        return membership

    async def compute_payout(
        self,
        auth: AuthContext,
        store_user_id: uuid.UUID,
        *,
        period_start: datetime,
        period_end: datetime,
    ) -> PayoutResponse:
        """What this employee is owed for `[period_start, period_end)`.
        Zeroes `manual_overtime_hours` afterwards (see module docstring) —
        this is a mutating "run payroll" call, not a read-only preview."""
        store_id = auth.require_store_id()
        membership = await self.get_employee(auth, store_user_id)

        shift_hours = await self._shift_overtime_hours(
            store_id, membership.user_id, start=period_start, end=period_end
        )
        manual_hours = Decimal(membership.manual_overtime_hours)
        total_overtime_hours = shift_hours + manual_hours

        base_pay = Decimal(membership.monthly_salary or _ZERO)
        overtime_rate = Decimal(
            membership.hourly_salary or _ZERO
        ) * settings.hr_overtime_multiplier
        overtime_pay = _money(total_overtime_hours * overtime_rate)

        if membership.manual_overtime_hours != _ZERO:
            await self._store_users.update_fields(
                membership, {"manual_overtime_hours": _ZERO}
            )
            await self._session.commit()

        return PayoutResponse(
            store_user_id=membership.id,
            email=membership.user.email,
            period_start=period_start,
            period_end=period_end,
            base_pay=_money(base_pay),
            shift_overtime_hours=shift_hours,
            manual_overtime_hours=manual_hours,
            overtime_hourly_rate=_money(overtime_rate),
            overtime_pay=overtime_pay,
            total_pay=_money(base_pay + overtime_pay),
            currency=settings.default_currency,
        )

    async def _shift_overtime_hours(
        self,
        store_id: uuid.UUID,
        employee_user_id: uuid.UUID,
        *,
        start: datetime,
        end: datetime,
    ) -> Decimal:
        shifts = await self._shifts.ended_shifts_in_window(
            store_id, employee_user_id, start=start, end=end
        )
        total = _ZERO
        for shift in shifts:
            if shift.ended_at is None:
                continue
            hours_worked = Decimal(
                (shift.ended_at - shift.started_at).total_seconds()
            ) / Decimal(3600)
            excess = hours_worked - settings.hr_overtime_threshold_hours
            if excess > _ZERO:
                total += excess
        return _money(total)


def _normalise_rates(
    basis: SalaryBasis, amount: Decimal
) -> tuple[Decimal, Decimal, Decimal]:
    """Monthly -> daily -> hourly, or the reverse, using the fixed ratios in
    settings. Always returns all three, in that order."""
    days_per_month = settings.hr_working_days_per_month
    hours_per_shift = settings.hr_standard_hours_per_shift

    if basis is SalaryBasis.MONTHLY:
        monthly = amount
        daily = monthly / days_per_month
        hourly = daily / hours_per_shift
    elif basis is SalaryBasis.DAILY:
        daily = amount
        monthly = daily * days_per_month
        hourly = daily / hours_per_shift
    else:  # HOURLY
        hourly = amount
        daily = hourly * hours_per_shift
        monthly = daily * days_per_month

    return _money(monthly), _money(daily), _money(hourly)


def _money(value: Decimal) -> Decimal:
    return Decimal(value).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
