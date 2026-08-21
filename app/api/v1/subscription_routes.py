"""Subscription endpoints (Section 17). Thin controllers only."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query

from app.core.permissions import Permission
from app.dependencies import ClientIp, DbSession, StoreAuth, require_permission
from app.schemas.common import ERROR_RESPONSES, SuccessResponse, ok
from app.schemas.subscription import (
    SubscribeRequest,
    SubscriptionPlanResponse,
    SubscriptionResponse,
)
from app.services.subscription_service import SubscriptionService

router = APIRouter(
    prefix="/subscriptions", tags=["subscriptions"], responses=ERROR_RESPONSES
)


def get_subscription_service(session: DbSession) -> SubscriptionService:
    return SubscriptionService(session)


SubscriptionServiceDep = Annotated[
    SubscriptionService, Depends(get_subscription_service)
]


# --- public plan catalogue ---------------------------------------------


@router.get(
    "/plans",
    response_model=SuccessResponse[list[SubscriptionPlanResponse]],
    summary="List active subscription plans",
)
async def list_plans(service: SubscriptionServiceDep) -> dict:
    plans = await service.list_active_plans()
    return ok([SubscriptionPlanResponse.model_validate(p) for p in plans])


# --- store-side -------------------------------------------------------


@router.post(
    "",
    response_model=SuccessResponse[SubscriptionResponse],
    summary="Subscribe the caller's store to a plan",
)
async def subscribe(
    payload: SubscribeRequest,
    service: SubscriptionServiceDep,
    ip: ClientIp,
    auth: Annotated[
        StoreAuth, Depends(require_permission(Permission.SUBSCRIPTION_MANAGE))
    ],
) -> dict:
    subscription = await service.subscribe(auth, payload.plan_code, ip_address=ip)
    return ok(
        SubscriptionResponse.model_validate(subscription),
        message="Subscribed",
    )


@router.get(
    "/current",
    response_model=SuccessResponse[SubscriptionResponse | None],
    summary="Get the caller's store's current live subscription",
)
async def get_current_subscription(
    service: SubscriptionServiceDep, auth: StoreAuth
) -> dict:
    subscription = await service.get_current_for_own_store(auth)
    return ok(
        SubscriptionResponse.model_validate(subscription) if subscription else None
    )


@router.get(
    "",
    response_model=SuccessResponse[list[SubscriptionResponse]],
    summary="List the caller's store's subscription history",
)
async def list_subscriptions(
    service: SubscriptionServiceDep,
    auth: StoreAuth,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> dict:
    rows = await service.list_for_own_store(auth, limit=limit, offset=offset)
    return ok([SubscriptionResponse.model_validate(s) for s in rows])


@router.post(
    "/{subscription_id}/cancel",
    response_model=SuccessResponse[SubscriptionResponse],
    summary="Cancel a subscription owned by the caller's store",
)
async def cancel_subscription(
    subscription_id: UUID,
    service: SubscriptionServiceDep,
    ip: ClientIp,
    auth: Annotated[
        StoreAuth, Depends(require_permission(Permission.SUBSCRIPTION_MANAGE))
    ],
) -> dict:
    subscription = await service.cancel_own_subscription(
        auth, subscription_id, ip_address=ip
    )
    return ok(
        SubscriptionResponse.model_validate(subscription),
        message="Subscription cancelled",
    )
