"""Customer profile endpoints (Section 6). Thin controllers only.

Every route here is scoped by `auth.customer_id` from the token; no route
takes a customer id as a path or query parameter (Section 6 / 29).
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends

from app.dependencies import CustomerAuth, DbSession
from app.schemas.common import ERROR_RESPONSES, SuccessResponse, ok
from app.schemas.customer import CustomerResponse, CustomerUpdateRequest
from app.services.customer_service import CustomerService

router = APIRouter(prefix="/customers", tags=["customers"], responses=ERROR_RESPONSES)


def get_customer_service(session: DbSession) -> CustomerService:
    return CustomerService(session)


CustomerServiceDep = Annotated[CustomerService, Depends(get_customer_service)]


@router.get(
    "/me",
    response_model=SuccessResponse[CustomerResponse],
    summary="Get the caller's own customer profile",
)
async def get_own_profile(service: CustomerServiceDep, auth: CustomerAuth) -> dict:
    customer = await service.get_own_profile(auth)
    return ok(CustomerResponse.model_validate(customer))


@router.patch(
    "/me",
    response_model=SuccessResponse[CustomerResponse],
    summary="Update the caller's own customer profile",
)
async def update_own_profile(
    payload: CustomerUpdateRequest, service: CustomerServiceDep, auth: CustomerAuth
) -> dict:
    customer = await service.update_own_profile(auth, payload)
    return ok(CustomerResponse.model_validate(customer), message="Profile updated")


@router.post(
    "/me/deactivate",
    response_model=SuccessResponse[CustomerResponse],
    summary="Deactivate the caller's own account (Section 6)",
)
async def deactivate_own_account(
    service: CustomerServiceDep, auth: CustomerAuth
) -> dict:
    customer = await service.deactivate_own_account(auth)
    return ok(CustomerResponse.model_validate(customer), message="Account deactivated")
