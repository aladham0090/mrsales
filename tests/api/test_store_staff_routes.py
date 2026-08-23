"""Store team (staff & roles) routes over the real HTTP layer (Section 8)."""

from __future__ import annotations

import uuid

import pytest

from app.core.enums import Role
from app.core.security import hash_password
from app.models.user import User
from tests.conftest import TEST_PASSWORD, store_auth_headers

pytestmark = pytest.mark.asyncio


async def test_list_store_users_returns_the_owner(app_client, store_factory):
    user, store, membership = await store_factory()
    headers = store_auth_headers(user, store, membership)

    response = await app_client.get("/api/v1/stores/me/users", headers=headers)

    assert response.status_code == 200
    body = response.json()
    assert body["success"] is True
    assert len(body["data"]) == 1
    assert body["data"][0]["email"] == user.email
    assert body["data"][0]["role"] == "STORE_OWNER"


async def test_employee_cannot_list_store_users(app_client, store_factory):
    user, store, membership = await store_factory(role=Role.STORE_EMPLOYEE)
    headers = store_auth_headers(user, store, membership)

    response = await app_client.get("/api/v1/stores/me/users", headers=headers)

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "PERMISSION_DENIED"


async def test_owner_adds_an_existing_platform_user_as_manager(
    app_client, store_factory, db_session
):
    owner, store, owner_membership = await store_factory()
    headers = store_auth_headers(owner, store, owner_membership)

    new_user = User(
        email=f"future-manager-{uuid.uuid4().hex[:8]}@example.com",
        password_hash=hash_password(TEST_PASSWORD),
        is_active=True,
        is_verified=True,
    )
    db_session.add(new_user)
    await db_session.commit()

    response = await app_client.post(
        "/api/v1/stores/me/users",
        headers=headers,
        json={"email": new_user.email, "role": "STORE_MANAGER"},
    )

    assert response.status_code == 201
    body = response.json()
    assert body["success"] is True
    assert body["data"]["email"] == new_user.email
    assert body["data"]["role"] == "STORE_MANAGER"
    assert body["data"]["is_active"] is True


async def test_adding_a_user_with_no_platform_account_is_404(app_client, store_factory):
    owner, store, owner_membership = await store_factory()
    headers = store_auth_headers(owner, store, owner_membership)

    response = await app_client.post(
        "/api/v1/stores/me/users",
        headers=headers,
        json={"email": "nobody@example.com", "role": "STORE_EMPLOYEE"},
    )

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "USER_NOT_FOUND"


async def test_adding_a_customer_role_is_rejected(app_client, store_factory, db_session):
    owner, store, owner_membership = await store_factory()
    headers = store_auth_headers(owner, store, owner_membership)

    new_user = User(
        email=f"cust-only-{uuid.uuid4().hex[:8]}@example.com",
        password_hash=hash_password(TEST_PASSWORD),
        is_active=True,
        is_verified=True,
    )
    db_session.add(new_user)
    await db_session.commit()

    response = await app_client.post(
        "/api/v1/stores/me/users",
        headers=headers,
        json={"email": new_user.email, "role": "CUSTOMER"},
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "ROLE_NOT_ASSIGNABLE"


async def test_owner_changes_a_members_role(app_client, store_factory, add_store_member):
    owner, store, owner_membership = await store_factory()
    _, member = await add_store_member(store.id, Role.STORE_EMPLOYEE)
    headers = store_auth_headers(owner, store, owner_membership)

    response = await app_client.patch(
        f"/api/v1/stores/me/users/{member.id}/role",
        headers=headers,
        json={"role": "STORE_MANAGER"},
    )

    assert response.status_code == 200
    assert response.json()["data"]["role"] == "STORE_MANAGER"


async def test_deactivating_a_member_removes_them(app_client, store_factory, add_store_member):
    owner, store, owner_membership = await store_factory()
    _, member = await add_store_member(store.id, Role.STORE_EMPLOYEE)
    headers = store_auth_headers(owner, store, owner_membership)

    response = await app_client.post(
        f"/api/v1/stores/me/users/{member.id}/deactivate", headers=headers
    )

    assert response.status_code == 200
    assert response.json()["data"]["is_active"] is False


async def test_cannot_demote_the_last_owner(app_client, store_factory):
    owner, store, owner_membership = await store_factory()
    headers = store_auth_headers(owner, store, owner_membership)

    response = await app_client.patch(
        f"/api/v1/stores/me/users/{owner_membership.id}/role",
        headers=headers,
        json={"role": "STORE_MANAGER"},
    )

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "LAST_OWNER_PROTECTED"


async def test_cannot_deactivate_the_last_owner(app_client, store_factory):
    owner, store, owner_membership = await store_factory()
    headers = store_auth_headers(owner, store, owner_membership)

    response = await app_client.post(
        f"/api/v1/stores/me/users/{owner_membership.id}/deactivate", headers=headers
    )

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "LAST_OWNER_PROTECTED"


async def test_staff_routes_are_scoped_to_the_callers_store(
    app_client, store_factory, add_store_member
):
    owner_a, store_a, membership_a = await store_factory()
    owner_b, store_b, membership_b = await store_factory()
    _, member_of_b = await add_store_member(store_b.id, Role.STORE_EMPLOYEE)

    headers_a = store_auth_headers(owner_a, store_a, membership_a)

    response = await app_client.patch(
        f"/api/v1/stores/me/users/{member_of_b.id}/role",
        headers=headers_a,
        json={"role": "STORE_MANAGER"},
    )

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "STORE_USER_NOT_FOUND"
