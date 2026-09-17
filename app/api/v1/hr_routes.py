"""HR endpoints (V1.0.0.7 round 2, Enhance.txt item 8). Thin controllers only."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query

from app.core.entitlements import StoreFeature
from app.core.permissions import Permission
from app.dependencies import (
    ClientIp,
    DbSession,
    StoreAuth,
    require_permission_and_paid_feature,
)
from app.schemas.common import ERROR_RESPONSES, SuccessResponse, ok
from app.schemas.hr import (
    EmployeeSalaryResponse,
    OvertimeAdjustmentRequest,
    PayoutResponse,
    SalaryUpdateRequest,
)
from app.services.hr_service import HrService

router = APIRouter(prefix="/hr", tags=["hr"], responses=ERROR_RESPONSES)


def get_hr_service(session: DbSession) -> HrService:
    return HrService(session)


HrServiceDep = Annotated[HrService, Depends(get_hr_service)]
HrAuth = Annotated[
    StoreAuth,
    Depends(require_permission_and_paid_feature(Permission.HR_MANAGE, StoreFeature.HR)),
]


@router.get(
    "/employees",
    response_model=SuccessResponse[list[EmployeeSalaryResponse]],
    summary="List the caller's store employees with their current salary setup",
)
async def list_employees(
    service: HrServiceDep,
    auth: HrAuth,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> dict:
    rows = await service.list_employees(auth, limit=limit, offset=offset)
    return ok([EmployeeSalaryResponse.model_validate(r) for r in rows])


@router.get(
    "/employees/{store_user_id}",
    response_model=SuccessResponse[EmployeeSalaryResponse],
    summary="Get one employee's current salary setup",
)
async def get_employee(store_user_id: UUID, service: HrServiceDep, auth: HrAuth) -> dict:
    row = await service.get_employee(auth, store_user_id)
    return ok(EmployeeSalaryResponse.model_validate(row))


@router.put(
    "/employees/{store_user_id}/salary",
    response_model=SuccessResponse[EmployeeSalaryResponse],
    summary="Set one employee's salary",
    description=(
        "The owner enters one figure in whichever unit they think in "
        "(monthly, daily, or hourly); the server normalises and stores all "
        "three rates."
    ),
)
async def set_salary(
    store_user_id: UUID,
    payload: SalaryUpdateRequest,
    service: HrServiceDep,
    auth: HrAuth,
    ip: ClientIp,
) -> dict:
    row = await service.set_salary(auth, store_user_id, payload, ip_address=ip)
    return ok(EmployeeSalaryResponse.model_validate(row), message="Salary updated")


@router.put(
    "/employees/{store_user_id}/overtime",
    response_model=SuccessResponse[EmployeeSalaryResponse],
    summary="Set manual overtime hours for the current pay period",
    description=(
        "For overtime the shift log can't see. Adds to (replaces) whatever "
        "manual overtime is already pending for this employee's next payout."
    ),
)
async def set_manual_overtime(
    store_user_id: UUID,
    payload: OvertimeAdjustmentRequest,
    service: HrServiceDep,
    auth: HrAuth,
    ip: ClientIp,
) -> dict:
    row = await service.set_manual_overtime(
        auth, store_user_id, payload.hours, ip_address=ip
    )
    return ok(EmployeeSalaryResponse.model_validate(row), message="Overtime recorded")


@router.get(
    "/employees/{store_user_id}/payout",
    response_model=SuccessResponse[PayoutResponse],
    summary="How much this employee is owed for a pay period",
    description=(
        "Base pay from their monthly rate plus overtime pay (shift-derived "
        "hours beyond the standard threshold, plus any manual hours). "
        "Running this resets the employee's pending manual overtime to 0."
    ),
)
async def compute_payout(
    store_user_id: UUID,
    period_start: datetime,
    period_end: datetime,
    service: HrServiceDep,
    auth: HrAuth,
) -> dict:
    result = await service.compute_payout(
        auth, store_user_id, period_start=period_start, period_end=period_end
    )
    return ok(result)
