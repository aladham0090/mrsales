"""Store endpoints (Sections 7, 8, 48). Thin controllers only."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status

from app.core.permissions import Permission
from app.dependencies import (
    ClientIp,
    DbSession,
    StoreAuth,
    require_permission,
    require_platform_admin,
)
from app.schemas.common import ERROR_RESPONSES, SuccessResponse, ok
from app.schemas.store import (
    PublicStoreResponse,
    StoreDeactivateRequest,
    StoreResponse,
    StoreStatusChangeRequest,
    StoreUpdateRequest,
    StoreUserInviteRequest,
    StoreUserResponse,
    StoreUserRoleChangeRequest,
)
from app.schemas.subscription import EntitlementsResponse
from app.services.store_service import StoreService
from app.services.subscription_service import SubscriptionService

router = APIRouter(prefix="/stores", tags=["stores"], responses=ERROR_RESPONSES)


def get_store_service(session: DbSession) -> StoreService:
    return StoreService(session)


def get_subscription_service(session: DbSession) -> SubscriptionService:
    return SubscriptionService(session)


StoreServiceDep = Annotated[StoreService, Depends(get_store_service)]
SubscriptionServiceDep = Annotated[
    SubscriptionService, Depends(get_subscription_service)
]


# --- public read path --------------------------------------------------


@router.get(
    "",
    response_model=SuccessResponse[list[PublicStoreResponse]],
    summary="List active stores",
)
async def list_public_stores(
    service: StoreServiceDep,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
    business_category: Annotated[str | None, Query(max_length=100)] = None,
) -> dict:
    stores = await service.list_public(
        limit=limit, offset=offset, business_category=business_category
    )
    return ok([PublicStoreResponse.model_validate(s) for s in stores])


@router.get(
    "/{store_id}/public",
    response_model=SuccessResponse[PublicStoreResponse],
    summary="Get a single active store's public listing",
)
async def get_public_store(store_id: UUID, service: StoreServiceDep) -> dict:
    store = await service.get_public(store_id)
    return ok(PublicStoreResponse.model_validate(store))


# --- own store profile ---------------------------------------------------


@router.get(
    "/me",
    response_model=SuccessResponse[StoreResponse],
    summary="Get the caller's own store profile",
)
async def get_own_store(service: StoreServiceDep, auth: StoreAuth) -> dict:
    store = await service.get_own_store(auth)
    return ok(StoreResponse.model_validate(store))


@router.get(
    "/me/entitlements",
    response_model=SuccessResponse[EntitlementsResponse],
    summary="Get the caller's store's subscription tier and unlocked features",
    description=(
        "`tier` is derived, never stored: PAID when the store has a live "
        "subscription, FREE otherwise. `features` is the allow-list of "
        "store-drawer feature keys the client uses to hide tiles; paid "
        "endpoints enforce the same list server-side."
    ),
)
async def get_own_store_entitlements(
    subscriptions: SubscriptionServiceDep, auth: StoreAuth
) -> dict:
    tier, features = await subscriptions.get_entitlements(auth)
    return ok(
        EntitlementsResponse(
            tier=tier,
            features=sorted(f.value for f in features),
        )
    )


@router.patch(
    "/me",
    response_model=SuccessResponse[StoreResponse],
    summary="Update the caller's own store profile",
)
async def update_own_store(
    payload: StoreUpdateRequest,
    service: StoreServiceDep,
    ip: ClientIp,
    auth: Annotated[StoreAuth, Depends(require_permission(Permission.STORE_MANAGE))],
) -> dict:
    store = await service.update_own_store(auth, payload, ip_address=ip)
    return ok(StoreResponse.model_validate(store), message="Store updated")


@router.post(
    "/me/deactivate",
    response_model=SuccessResponse[StoreResponse],
    summary="Deactivate the caller's own store (Section 48)",
)
async def deactivate_own_store(
    payload: StoreDeactivateRequest,
    service: StoreServiceDep,
    ip: ClientIp,
    auth: Annotated[StoreAuth, Depends(require_permission(Permission.STORE_MANAGE))],
) -> dict:
    store = await service.deactivate_own_store(
        auth, reason=payload.reason, ip_address=ip
    )
    return ok(StoreResponse.model_validate(store), message="Store deactivated")


# --- platform admin -------------------------------------------------------


@router.post(
    "/{store_id}/status",
    response_model=SuccessResponse[StoreResponse],
    summary="Set a store's status (platform admin only, Section 7)",
)
async def set_store_status(
    store_id: UUID,
    payload: StoreStatusChangeRequest,
    service: StoreServiceDep,
    ip: ClientIp,
    auth: Annotated[StoreAuth, Depends(require_platform_admin())],
) -> dict:
    store = await service.set_status_as_platform_admin(
        auth, store_id, payload.status, reason=payload.reason, ip_address=ip
    )
    return ok(StoreResponse.model_validate(store), message="Store status updated")


# --- store users (Section 8) -----------------------------------------------


@router.get(
    "/me/users",
    response_model=SuccessResponse[list[StoreUserResponse]],
    summary="List the caller's store team members",
)
async def list_store_users(
    service: StoreServiceDep,
    auth: Annotated[
        StoreAuth, Depends(require_permission(Permission.STORE_USER_MANAGE))
    ],
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> dict:
    members = await service.list_store_users(auth, limit=limit, offset=offset)
    return ok([StoreUserResponse.model_validate(m) for m in members])


@router.post(
    "/me/users",
    status_code=status.HTTP_201_CREATED,
    response_model=SuccessResponse[StoreUserResponse],
    summary="Add an existing platform user to the caller's store",
)
async def add_store_user(
    payload: StoreUserInviteRequest,
    service: StoreServiceDep,
    ip: ClientIp,
    auth: Annotated[
        StoreAuth, Depends(require_permission(Permission.STORE_USER_MANAGE))
    ],
) -> dict:
    membership = await service.add_store_user(auth, payload, ip_address=ip)
    return ok(
        StoreUserResponse.model_validate(membership), message="Store user added"
    )


@router.patch(
    "/me/users/{store_user_id}/role",
    response_model=SuccessResponse[StoreUserResponse],
    summary="Change a store team member's role",
)
async def change_store_user_role(
    store_user_id: UUID,
    payload: StoreUserRoleChangeRequest,
    service: StoreServiceDep,
    ip: ClientIp,
    auth: Annotated[
        StoreAuth, Depends(require_permission(Permission.STORE_USER_MANAGE))
    ],
) -> dict:
    membership = await service.change_store_user_role(
        auth, store_user_id, payload, ip_address=ip
    )
    return ok(StoreUserResponse.model_validate(membership), message="Role updated")


@router.post(
    "/me/users/{store_user_id}/deactivate",
    response_model=SuccessResponse[StoreUserResponse],
    summary="Remove a store team member",
)
async def deactivate_store_user(
    store_user_id: UUID,
    service: StoreServiceDep,
    ip: ClientIp,
    auth: Annotated[
        StoreAuth, Depends(require_permission(Permission.STORE_USER_MANAGE))
    ],
) -> dict:
    membership = await service.deactivate_store_user(
        auth, store_user_id, ip_address=ip
    )
    return ok(
        StoreUserResponse.model_validate(membership), message="Store user removed"
    )
