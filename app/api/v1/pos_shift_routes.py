"""Employee POS shift endpoints (V1.0.0.5). Thin controllers only.

Prefix `/stores/me/pos-shifts`, scoped to the caller's own store server-side.
Open / close / current / one-report require `pos_shift:manage` (cashier tier
and up) AND a paid subscription (`StoreFeature.POS_ORDERS`) — a shift only
makes sense where the POS does. Listing every shift additionally requires
`report:read` (managers / owners) so an owner can review all employees.
"""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status

from app.core.entitlements import StoreFeature
from app.core.enums import ShiftStatus
from app.core.permissions import Permission
from app.dependencies import (
    ClientIp,
    DbSession,
    StoreAuth,
    require_permission_and_paid_feature,
)
from app.schemas.common import ERROR_RESPONSES, PagedResult, SuccessResponse, ok
from app.schemas.pos_shift import PosShiftReportResponse, PosShiftResponse
from app.services.pos_shift_service import PosShiftService

router = APIRouter(
    prefix="/stores/me/pos-shifts",
    tags=["pos-shifts"],
    responses=ERROR_RESPONSES,
)


def get_shift_service(session: DbSession) -> PosShiftService:
    return PosShiftService(session)


ShiftServiceDep = Annotated[PosShiftService, Depends(get_shift_service)]

_ShiftAuth = Annotated[
    StoreAuth,
    Depends(
        require_permission_and_paid_feature(
            Permission.POS_SHIFT_MANAGE, StoreFeature.POS_ORDERS
        )
    ),
]
# Listing every employee's shifts is a reporting action.
_ReportAuth = Annotated[
    StoreAuth,
    Depends(
        require_permission_and_paid_feature(
            Permission.REPORT_READ, StoreFeature.POS_ORDERS
        )
    ),
]


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    response_model=SuccessResponse[PosShiftResponse],
    summary="Start a shift (the (+) button on Create Order)",
)
async def open_shift(
    service: ShiftServiceDep, ip: ClientIp, auth: _ShiftAuth
) -> dict:
    shift = await service.open(auth, ip_address=ip)
    return ok(
        PosShiftResponse.model_validate(shift), message="Shift started"
    )


@router.get(
    "/current",
    response_model=SuccessResponse[PosShiftResponse | None],
    summary="The caller's open shift, or null",
)
async def current_shift(service: ShiftServiceDep, auth: _ShiftAuth) -> dict:
    shift = await service.current(auth)
    return ok(
        PosShiftResponse.model_validate(shift) if shift is not None else None
    )


@router.get(
    "",
    response_model=SuccessResponse[PagedResult[PosShiftResponse]],
    summary="List the store's shifts (report:read)",
)
async def list_shifts(
    service: ShiftServiceDep,
    auth: _ReportAuth,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
    shift_status: ShiftStatus | None = None,
    employee_user_id: UUID | None = None,
) -> dict:
    rows, total = await service.list_for_store(
        auth,
        limit=limit,
        offset=offset,
        status=shift_status,
        employee_user_id=employee_user_id,
    )
    return ok(
        PagedResult(
            items=[PosShiftResponse.model_validate(s) for s in rows],
            total=total,
            limit=limit,
            offset=offset,
        )
    )


@router.get(
    "/{shift_id}/report",
    response_model=SuccessResponse[PosShiftReportResponse],
    summary="One shift's full report (owner sees any; employee sees own)",
)
async def shift_report(
    shift_id: UUID, service: ShiftServiceDep, auth: _ShiftAuth
) -> dict:
    return ok(await service.report(auth, shift_id))


@router.post(
    "/{shift_id}/close",
    response_model=SuccessResponse[PosShiftResponse],
    summary="End the shift and freeze its report",
)
async def close_shift(
    shift_id: UUID, service: ShiftServiceDep, ip: ClientIp, auth: _ShiftAuth
) -> dict:
    shift = await service.close(auth, shift_id, ip_address=ip)
    return ok(
        PosShiftResponse.model_validate(shift), message="Shift ended"
    )
