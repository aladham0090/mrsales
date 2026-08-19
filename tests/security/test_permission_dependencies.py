"""Phase 3: the RBAC dependency factory (Section 29).

Uses a throwaway FastAPI app so these checks do not depend on Phase 6 routes.
"""

from __future__ import annotations

from collections.abc import AsyncGenerator

import pytest
from fastapi import Depends, FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.enums import AuthContextType, Role, StoreStatus
from app.core.exceptions import register_exception_handlers
from app.core.permissions import Permission
from app.core.security import create_access_token
from app.database.session import get_db_session
from app.dependencies import require_permission

pytestmark = pytest.mark.asyncio


def _probe_app(permission: Permission, session_factory) -> FastAPI:
    application = FastAPI()
    register_exception_handlers(application)

    async def _override() -> AsyncGenerator[AsyncSession, None]:
        session = session_factory()
        try:
            yield session
        finally:
            await session.close()

    application.dependency_overrides[get_db_session] = _override

    @application.post("/guarded")
    async def guarded(auth=Depends(require_permission(permission))) -> dict:
        return {"store_id": str(auth.store_id)}

    return application


async def _call(application: FastAPI, token: str):
    async with AsyncClient(
        transport=ASGITransport(app=application), base_url="http://probe"
    ) as client:
        return await client.post(
            "/guarded", headers={"Authorization": f"Bearer {token}"}
        )


def _store_token(user_id, store_id, store_user_id, role: Role) -> str:
    return create_access_token(
        user_id=user_id,
        context_type=AuthContextType.STORE_USER,
        role=role,
        store_id=store_id,
        store_user_id=store_user_id,
    )


async def test_owner_passes_discount_write(store_factory, session_factory):
    user, store, membership = await store_factory(role=Role.STORE_OWNER)
    application = _probe_app(Permission.DISCOUNT_WRITE, session_factory)

    response = await _call(
        application, _store_token(user.id, store.id, membership.id, Role.STORE_OWNER)
    )

    assert response.status_code == 200


async def test_employee_denied_discount_write(store_factory, session_factory):
    """Section 37: role restrictions. An employee cannot configure discounts."""
    user, store, membership = await store_factory(role=Role.STORE_EMPLOYEE)
    application = _probe_app(Permission.DISCOUNT_WRITE, session_factory)

    response = await _call(
        application, _store_token(user.id, store.id, membership.id, Role.STORE_EMPLOYEE)
    )

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "PERMISSION_DENIED"
    assert response.json()["error"]["details"]["required_permission"] == "discount:write"


async def test_manager_denied_delivery_write(store_factory, session_factory):
    user, store, membership = await store_factory(role=Role.STORE_MANAGER)
    application = _probe_app(Permission.DELIVERY_WRITE, session_factory)

    response = await _call(
        application, _store_token(user.id, store.id, membership.id, Role.STORE_MANAGER)
    )

    assert response.status_code == 403


async def test_write_permission_requires_active_store(store_factory, session_factory):
    """Section 48: a deactivated store is read-only, even for its owner."""
    user, store, membership = await store_factory(
        role=Role.STORE_OWNER, status=StoreStatus.DEACTIVATED, is_active=False
    )
    application = _probe_app(Permission.PRODUCT_WRITE, session_factory)

    response = await _call(
        application, _store_token(user.id, store.id, membership.id, Role.STORE_OWNER)
    )

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "STORE_INACTIVE"


async def test_suspended_store_is_read_only(store_factory, session_factory):
    user, store, membership = await store_factory(
        role=Role.STORE_OWNER, status=StoreStatus.SUSPENDED
    )
    application = _probe_app(Permission.PRODUCT_WRITE, session_factory)

    response = await _call(
        application, _store_token(user.id, store.id, membership.id, Role.STORE_OWNER)
    )

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "STORE_INACTIVE"


async def test_role_in_token_cannot_be_escalated_beyond_matrix(
    store_factory, session_factory
):
    """A token's role only maps to the matrix; it cannot carry ad-hoc grants."""
    user, store, membership = await store_factory(role=Role.STORE_EMPLOYEE)
    application = _probe_app(Permission.PLATFORM_MANAGE_STORES, session_factory)

    response = await _call(
        application, _store_token(user.id, store.id, membership.id, Role.STORE_EMPLOYEE)
    )

    assert response.status_code == 403
