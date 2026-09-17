"""FastAPI dependency wiring (Sections 9, 29).

This is the only module in the transport layer allowed to touch
`app/database/` (see ARCHITECTURE.md section 1). Routes depend on the helpers
here; they never build an `AuthContext` themselves.

Authorization answers all five Section 29 questions:
  WHO      -> AuthContext.user_id
  ROLE     -> AuthContext.role
  STORE    -> AuthContext.store_id, derived from the token, never the request
  RESOURCE -> the service/repository tenant-scoped lookup
  ALLOWED  -> require_permission(...) against the RBAC matrix
"""

from __future__ import annotations

import uuid
from collections.abc import Awaitable, Callable
from typing import Annotated

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.entitlements import StoreFeature, tier_allows
from app.core.exceptions import (
    ForbiddenException,
    SubscriptionRequiredException,
    UnauthorizedException,
)
from app.core.permissions import WRITE_PERMISSIONS, Permission
from app.core.security import AuthContext, auth_context_from_token
from app.database.session import get_db_session
from app.repositories.store_repository import StoreRepository
from app.services.subscription_service import SubscriptionService
from app.services.token_service import TokenRevocationService

# auto_error=False so a missing header raises our own enveloped 401 rather than
# FastAPI's default `{"detail": ...}` shape.
_bearer_scheme = HTTPBearer(auto_error=False, scheme_name="BearerAuth")

DbSession = Annotated[AsyncSession, Depends(get_db_session)]

_revocation = TokenRevocationService()


def client_ip(request: Request) -> str | None:
    """Best-effort client IP for audit logs and login throttling.

    `X-Forwarded-For` is only meaningful behind a trusted proxy; we take the
    left-most hop and never use it for authorization decisions.
    """
    forwarded = request.headers.get("X-Forwarded-For")
    if forwarded:
        return forwarded.split(",")[0].strip() or None
    return request.client.host if request.client else None


ClientIp = Annotated[str | None, Depends(client_ip)]


async def get_auth_context(
    credentials: Annotated[
        HTTPAuthorizationCredentials | None, Depends(_bearer_scheme)
    ],
) -> AuthContext:
    """Validate the bearer token and produce the single-context identity."""
    if credentials is None or not credentials.credentials:
        raise UnauthorizedException(
            "Authentication is required", error_code="MISSING_CREDENTIALS"
        )
    if credentials.scheme.lower() != "bearer":
        raise UnauthorizedException(
            "Unsupported authorization scheme", error_code="TOKEN_INVALID"
        )
    context = auth_context_from_token(credentials.credentials)
    if await _revocation.is_revoked(context.token_id):
        raise UnauthorizedException(
            "Token is no longer valid", error_code="TOKEN_REVOKED"
        )
    return context


CurrentAuth = Annotated[AuthContext, Depends(get_auth_context)]


async def get_token_payload(
    credentials: Annotated[
        HTTPAuthorizationCredentials | None, Depends(_bearer_scheme)
    ],
) -> dict:
    """Raw access-token claims. Needed only by logout, to revoke by `jti`/`exp`."""
    from app.core.enums import TokenType
    from app.core.security import decode_token

    if credentials is None or not credentials.credentials:
        raise UnauthorizedException(
            "Authentication is required", error_code="MISSING_CREDENTIALS"
        )
    return decode_token(credentials.credentials, expected_type=TokenType.ACCESS)


TokenPayload = Annotated[dict, Depends(get_token_payload)]


async def require_customer(auth: CurrentAuth) -> AuthContext:
    """Customer-context routes. A store-user token is rejected (Section 6)."""
    if not auth.is_customer or auth.customer_id is None:
        raise ForbiddenException(
            "This endpoint requires a customer session",
            error_code="CUSTOMER_CONTEXT_REQUIRED",
        )
    return auth


CustomerAuth = Annotated[AuthContext, Depends(require_customer)]


async def require_store_user(auth: CurrentAuth) -> AuthContext:
    """Store-side routes. A customer token is rejected (Section 6)."""
    if not auth.is_store_user or auth.store_id is None:
        raise ForbiddenException(
            "This endpoint requires a store-user session",
            error_code="STORE_CONTEXT_REQUIRED",
        )
    return auth


StoreAuth = Annotated[AuthContext, Depends(require_store_user)]


def require_permission(
    permission: Permission,
) -> Callable[..., Awaitable[AuthContext]]:
    """Dependency factory: role must hold `permission` per the RBAC matrix.

    Write permissions additionally require an ACTIVE store, so a deactivated
    store is read-only (Section 48).
    """

    async def _dependency(
        auth: StoreAuth,
        session: DbSession,
    ) -> AuthContext:
        if not auth.has_permission(permission):
            raise ForbiddenException(
                "Your role does not allow this action",
                error_code="PERMISSION_DENIED",
                details={"required_permission": permission.value},
            )
        if permission in WRITE_PERMISSIONS:
            await _assert_store_active(session, auth.require_store_id())
        return auth

    return _dependency


def require_paid_feature(
    feature: StoreFeature,
) -> Callable[..., Awaitable[AuthContext]]:
    """Dependency factory: the caller's store must be on a tier that unlocks
    `feature` (V1.0.0.4). A FREE-tier store hitting a paid endpoint gets a
    403 with code `SUBSCRIPTION_REQUIRED`.

    This only checks the tier. Pair it with `require_permission` on the same
    route (as a separate dependency) so the role is verified too.
    """

    async def _dependency(auth: StoreAuth, session: DbSession) -> AuthContext:
        tier = await SubscriptionService(session).get_effective_tier(auth)
        if not tier_allows(tier, feature):
            raise SubscriptionRequiredException(
                "This feature is only available on a paid plan",
                details={"feature": feature.value, "tier": tier.value},
            )
        return auth

    return _dependency


def require_permission_and_paid_feature(
    permission: Permission, feature: StoreFeature
) -> Callable[..., Awaitable[AuthContext]]:
    """One dependency that enforces the role first, then the paid tier.

    Order matters for the error the caller sees: a store employee gets 403
    `PERMISSION_DENIED` (their role is the problem, not the plan); an
    owner/manager on the free tier gets 403 `SUBSCRIPTION_REQUIRED`.
    """

    async def _dependency(auth: StoreAuth, session: DbSession) -> AuthContext:
        if not auth.has_permission(permission):
            raise ForbiddenException(
                "Your role does not allow this action",
                error_code="PERMISSION_DENIED",
                details={"required_permission": permission.value},
            )
        if permission in WRITE_PERMISSIONS:
            await _assert_store_active(session, auth.require_store_id())
        tier = await SubscriptionService(session).get_effective_tier(auth)
        if not tier_allows(tier, feature):
            raise SubscriptionRequiredException(
                "This feature is only available on a paid plan",
                details={"feature": feature.value, "tier": tier.value},
            )
        return auth

    return _dependency


def require_permission_allow_query_token(
    permission: Permission,
) -> Callable[..., Awaitable[AuthContext]]:
    """Same authorization as `require_permission`, but also accepts the
    access token via `?access_token=` when no Authorization header is
    present.

    Reserved for the one route a browser can only reach by full navigation
    (CSV export opened in a new tab) rather than a fetch/XHR call that can
    set headers. Every other route stays header-only (Section 29) - this is
    not a general auth relaxation.
    """

    async def _dependency(
        request: Request,
        credentials: Annotated[
            HTTPAuthorizationCredentials | None, Depends(_bearer_scheme)
        ],
        session: DbSession,
    ) -> AuthContext:
        token = credentials.credentials if credentials else None
        if token is None:
            token = request.query_params.get("access_token")
        if not token:
            raise UnauthorizedException(
                "Authentication is required", error_code="MISSING_CREDENTIALS"
            )
        context = auth_context_from_token(token)
        if await _revocation.is_revoked(context.token_id):
            raise UnauthorizedException(
                "Token is no longer valid", error_code="TOKEN_REVOKED"
            )
        if not context.is_store_user or context.store_id is None:
            raise ForbiddenException(
                "This endpoint requires a store-user session",
                error_code="STORE_CONTEXT_REQUIRED",
            )
        if not context.has_permission(permission):
            raise ForbiddenException(
                "Your role does not allow this action",
                error_code="PERMISSION_DENIED",
                details={"required_permission": permission.value},
            )
        return context

    return _dependency


async def require_admin(auth: CurrentAuth) -> AuthContext:
    """Admin dashboard round: gate for the single hardcoded super-admin
    identity. Rejects a customer or store_user token even if presented —
    `is_admin_context` checks `context_type`, never `role`, so this cannot be
    satisfied by any `store_users` row (see `AuthContext.is_platform_admin`
    for that separate, pre-existing Section-7 concept)."""
    if not auth.is_admin_context:
        raise ForbiddenException(
            "This endpoint requires the platform admin session",
            error_code="ADMIN_CONTEXT_REQUIRED",
        )
    return auth


AdminAuth = Annotated[AuthContext, Depends(require_admin)]


def require_platform_admin() -> Callable[..., Awaitable[AuthContext]]:
    async def _dependency(auth: StoreAuth) -> AuthContext:
        if not auth.is_platform_admin:
            raise ForbiddenException(
                "Platform administrator access is required",
                error_code="PLATFORM_ADMIN_REQUIRED",
            )
        return auth

    return _dependency


async def _assert_store_active(session: AsyncSession, store_id: uuid.UUID) -> None:
    store = await StoreRepository(session).get_active(store_id)
    if store is None:
        raise ForbiddenException(
            "This store is not currently active", error_code="STORE_INACTIVE"
        )


def get_revocation_service() -> TokenRevocationService:
    return _revocation
