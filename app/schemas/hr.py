"""HR API contracts (V1.0.0.7 round 2, Enhance.txt item 8)."""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

from app.core.enums import Role, SalaryBasis


class SalaryUpdateRequest(BaseModel):
    """The owner enters exactly one figure, in whichever unit they think in;
    the server normalises the other two (`HrService.set_salary`)."""

    model_config = ConfigDict(extra="forbid")

    salary_basis: SalaryBasis
    amount: Decimal = Field(gt=0, le=Decimal("9999999.99"))


class OvertimeAdjustmentRequest(BaseModel):
    """Manager/owner override for the current pay period, e.g. overtime the
    shift log can't see (an off-app task, a manually-logged extra day)."""

    model_config = ConfigDict(extra="forbid")

    hours: Decimal = Field(ge=0, le=Decimal("999.99"))


class EmployeeSalaryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    store_user_id: uuid.UUID
    user_id: uuid.UUID
    email: str
    role: Role
    salary_basis: SalaryBasis | None
    monthly_salary: Decimal | None
    daily_salary: Decimal | None
    hourly_salary: Decimal | None
    manual_overtime_hours: Decimal


class PayoutResponse(BaseModel):
    """What one employee is owed for `[period_start, period_end)`: base pay
    from their monthly rate, plus overtime pay from shift-derived hours
    beyond the standard threshold, plus any manager-entered manual hours."""

    store_user_id: uuid.UUID
    email: str
    period_start: datetime
    period_end: datetime
    base_pay: Decimal
    shift_overtime_hours: Decimal
    manual_overtime_hours: Decimal
    overtime_hourly_rate: Decimal
    overtime_pay: Decimal
    total_pay: Decimal
    currency: str
