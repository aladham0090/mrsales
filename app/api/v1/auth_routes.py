"""Authentication endpoints (Section 19).

Thin controllers: parse -> call service -> wrap in the Section 20 envelope.
Two separate login endpoints exist by design, one per identity context
(Section 6 / ARCHITECTURE.md section 4).
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, status

from app.dependencies import ClientIp, CurrentAuth, DbSession, TokenPayload
from app.schemas.auth import (
    AccessTokenOnly,
    ChangePasswordRequest,
    CustomerAuthResult,
    CustomerRegisterRequest,
    GoogleAuthRequest,
    LoginRequest,
    LogoutRequest,
    RefreshRequest,
    StoreAuthResult,
    StoreGoogleAuthRequest,
    StoreLoginRequest,
    StoreRegisterRequest,
)
from app.schemas.common import ERROR_RESPONSES, SuccessResponse, ok
from app.services.auth_service import AuthService

router = APIRouter(prefix="/auth", tags=["auth"], responses=ERROR_RESPONSES)


def get_auth_service(session: DbSession) -> AuthService:
    return AuthService(session)


AuthServiceDep = Annotated[AuthService, Depends(get_auth_service)]


@router.post(
    "/register/customer",
    status_code=status.HTTP_201_CREATED,
    response_model=SuccessResponse[CustomerAuthResult],
    summary="Register a customer account",
    description=(
        "Creates a `users` row plus a `customers` profile and returns a "
        "customer-context token pair. Public endpoint. Does not create any "
        "store-side identity."
    ),
)
async def register_customer(
    payload: CustomerRegisterRequest, service: AuthServiceDep, ip: ClientIp
) -> dict:
    result = await service.register_customer(payload, ip_address=ip)
    return ok(result, message="Account created")


@router.post(
    "/register/store",
    status_code=status.HTTP_201_CREATED,
    response_model=SuccessResponse[StoreAuthResult],
    summary="Register a store and its owner",
    description=(
        "Creates a `users` row, a `stores` row, and a STORE_OWNER `store_users` "
        "membership, then returns a store-user-context token pair. Public "
        "endpoint. Does not create a customer identity."
    ),
)
async def register_store(
    payload: StoreRegisterRequest, service: AuthServiceDep, ip: ClientIp
) -> dict:
    result = await service.register_store_owner(payload, ip_address=ip)
    return ok(result, message="Store created")


@router.post(
    "/customer/login",
    response_model=SuccessResponse[CustomerAuthResult],
    summary="Log in as a customer",
    description=(
        "Issues a token with `ctx=customer`. Rate limited per email and per IP. "
        "Returns 401 with a generic message for any credential failure."
    ),
)
async def login_customer(
    payload: LoginRequest, service: AuthServiceDep, ip: ClientIp
) -> dict:
    result = await service.login_customer(
        payload.email, payload.password, ip_address=ip
    )
    return ok(result)


@router.post(
    "/store/login",
    response_model=SuccessResponse[StoreAuthResult],
    summary="Log in as a store user",
    description=(
        "Issues a token with `ctx=store_user` carrying `store_id` and `role`. "
        "`store_id` in the body only selects among the caller's own verified "
        "memberships; it never grants access."
    ),
)
async def login_store_user(
    payload: StoreLoginRequest, service: AuthServiceDep, ip: ClientIp
) -> dict:
    result = await service.login_store_user(
        payload.email, payload.password, store_id=payload.store_id, ip_address=ip
    )
    return ok(result)


@router.post(
    "/customer/google",
    response_model=SuccessResponse[CustomerAuthResult],
    summary="Sign in (or sign up) as a customer with Google",
    description=(
        "Verifies the Google ID token from the app's `google_sign_in` flow. "
        "If the email matches an existing customer, logs them in; otherwise "
        "creates a new customer account, already verified (Google confirmed "
        "the email). Issues a token with `ctx=customer`, same as email/password "
        "login."
    ),
)
async def auth_customer_google(
    payload: GoogleAuthRequest, service: AuthServiceDep, ip: ClientIp
) -> dict:
    result = await service.auth_customer_google(payload.id_token, ip_address=ip)
    return ok(result)


@router.post(
    "/store/google",
    response_model=SuccessResponse[StoreAuthResult],
    summary="Sign in (or sign up) as a store owner with Google",
    description=(
        "Verifies the Google ID token from the app's `google_sign_in` flow. "
        "If the email matches an existing store user, logs them in; otherwise "
        "creates a new store with the caller as STORE_OWNER. `store_name` is "
        "used only when creating a new store."
    ),
)
async def auth_store_google(
    payload: StoreGoogleAuthRequest, service: AuthServiceDep, ip: ClientIp
) -> dict:
    result = await service.auth_store_google(
        payload.id_token, store_name=payload.store_name, ip_address=ip
    )
    return ok(result)


@router.post(
    "/refresh",
    response_model=SuccessResponse[AccessTokenOnly],
    summary="Exchange a refresh token for a new access token",
    description=(
        "The new access token always carries the same identity context as the "
        "refresh token. Context switching is impossible by construction."
    ),
)
async def refresh(payload: RefreshRequest, service: AuthServiceDep) -> dict:
    result = await service.refresh_access_token(payload.refresh_token)
    return ok(result)


@router.post(
    "/logout",
    response_model=SuccessResponse[None],
    summary="Revoke the current tokens",
    description=(
        "Requires authentication. Adds the presented access token's `jti` (and "
        "the supplied refresh token's, if any) to the revocation list."
    ),
)
async def logout(
    payload: LogoutRequest,
    service: AuthServiceDep,
    auth: CurrentAuth,
    claims: TokenPayload,
    ip: ClientIp,
) -> dict:
    await service.logout(
        access_token_id=str(claims.get("jti", "")),
        access_token_expires_at=int(claims["exp"]),
        refresh_token=payload.refresh_token,
        actor_user_id=auth.user_id,
        store_id=auth.store_id,
        ip_address=ip,
    )
    return ok(None, message="Signed out")


@router.post(
    "/me/password",
    response_model=SuccessResponse[None],
    summary="Change the current account's password",
    description=(
        "Requires authentication in any context. Verifies `old_password` "
        "against the stored hash and, if correct, replaces it with "
        "`new_password`. The identity is taken from the token, never the "
        "body. Returns 401 INVALID_CREDENTIALS if the old password is wrong."
    ),
)
async def change_password(
    payload: ChangePasswordRequest,
    service: AuthServiceDep,
    auth: CurrentAuth,
    ip: ClientIp,
) -> dict:
    await service.change_password(
        user_id=auth.user_id,
        old_password=payload.old_password,
        new_password=payload.new_password,
        ip_address=ip,
    )
    return ok(None, message="Password changed")


@router.get(
    "/me",
    response_model=SuccessResponse[dict],
    summary="Describe the authenticated identity",
    description="Returns the active context, role, and permissions of the caller.",
)
async def me(auth: CurrentAuth) -> dict:
    return ok(
        {
            "user_id": str(auth.user_id),
            "context": auth.context_type.value,
            "role": auth.role.value,
            "customer_id": str(auth.customer_id) if auth.customer_id else None,
            "store_id": str(auth.store_id) if auth.store_id else None,
            "is_verified": auth.is_verified,
            "permissions": sorted(p.value for p in auth.permissions),
        }
    )
