"""Tenancy and identity separation for the supplier/inventory module.

Cross-store access returns 404 rather than 403 — confirming existence would be
an enumeration oracle (ARCHITECTURE.md section 3).
"""

from __future__ import annotations

import pytest

from app.core.enums import Role
from tests.conftest import customer_auth_headers, store_auth_headers

pytestmark = [pytest.mark.asyncio, pytest.mark.security]


async def _create_supplier(app_client, headers, name: str = "Acme") -> str:
    response = await app_client.post(
        "/api/v1/suppliers", headers=headers, json={"name": name}
    )
    assert response.status_code == 201
    return response.json()["data"]["id"]


async def test_cross_store_supplier_read_is_404(app_client, store_factory):
    user_a, store_a, membership_a = await store_factory()
    user_b, store_b, membership_b = await store_factory()
    supplier_id = await _create_supplier(
        app_client, store_auth_headers(user_a, store_a, membership_a)
    )

    response = await app_client.get(
        f"/api/v1/suppliers/{supplier_id}",
        headers=store_auth_headers(user_b, store_b, membership_b),
    )

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "SUPPLIER_NOT_FOUND"


async def test_cross_store_supplier_update_is_404(app_client, store_factory):
    user_a, store_a, membership_a = await store_factory()
    user_b, store_b, membership_b = await store_factory()
    supplier_id = await _create_supplier(
        app_client, store_auth_headers(user_a, store_a, membership_a)
    )

    response = await app_client.patch(
        f"/api/v1/suppliers/{supplier_id}",
        headers=store_auth_headers(user_b, store_b, membership_b),
        json={"name": "Hijacked"},
    )

    assert response.status_code == 404


async def test_cross_store_supplier_deactivate_is_404(app_client, store_factory):
    user_a, store_a, membership_a = await store_factory()
    user_b, store_b, membership_b = await store_factory()
    supplier_id = await _create_supplier(
        app_client, store_auth_headers(user_a, store_a, membership_a)
    )

    response = await app_client.post(
        f"/api/v1/suppliers/{supplier_id}/deactivate",
        headers=store_auth_headers(user_b, store_b, membership_b),
    )

    assert response.status_code == 404


async def test_store_id_in_body_cannot_retarget_a_supplier(
    app_client, store_factory, db_session
):
    """Tenant scope comes from the token, never the request body."""
    user_a, store_a, membership_a = await store_factory()
    _, store_b, _ = await store_factory()
    headers = store_auth_headers(user_a, store_a, membership_a)

    response = await app_client.post(
        "/api/v1/suppliers",
        headers=headers,
        json={"name": "Acme", "store_id": str(store_b.id)},
    )

    # extra="forbid" rejects the smuggled field outright.
    assert response.status_code == 422


async def test_customer_token_rejected_on_every_supplier_route(
    app_client, customer_factory
):
    user, customer = await customer_factory()
    headers = customer_auth_headers(user, customer)

    for method, path in (
        ("get", "/api/v1/suppliers"),
        ("post", "/api/v1/suppliers"),
    ):
        response = await getattr(app_client, method)(
            path, headers=headers, **({"json": {"name": "x"}} if method == "post" else {})
        )
        assert response.status_code == 403
        assert response.json()["error"]["code"] == "STORE_CONTEXT_REQUIRED"


async def test_employee_cannot_manage_suppliers(app_client, store_factory):
    user, store, membership = await store_factory(role=Role.STORE_EMPLOYEE)

    response = await app_client.post(
        "/api/v1/suppliers",
        headers=store_auth_headers(user, store, membership),
        json={"name": "Employee supplier"},
    )

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "PERMISSION_DENIED"
