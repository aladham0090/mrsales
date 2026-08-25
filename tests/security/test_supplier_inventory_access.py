"""Tenancy and identity separation for the supplier/inventory module.

Cross-store access returns 404 rather than 403 — confirming existence would be
an enumeration oracle (ARCHITECTURE.md section 3).
"""

from __future__ import annotations

import uuid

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


async def test_cross_store_stock_adjustment_is_404(
    app_client, store_factory, product_factory
):
    user_a, store_a, membership_a = await store_factory()
    _, store_b, _ = await store_factory()
    foreign_product = await product_factory(store_b.id)

    response = await app_client.post(
        f"/api/v1/inventory/products/{foreign_product.id}/adjust",
        headers=store_auth_headers(user_a, store_a, membership_a),
        json={"new_quantity": "99"},
    )

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "PRODUCT_NOT_FOUND"


async def test_movement_ledger_never_leaks_another_stores_rows(
    app_client, store_factory, product_factory
):
    user_a, store_a, membership_a = await store_factory()
    user_b, store_b, membership_b = await store_factory()
    product_b = await product_factory(store_b.id)
    await app_client.post(
        f"/api/v1/inventory/products/{product_b.id}/adjust",
        headers=store_auth_headers(user_b, store_b, membership_b),
        json={"new_quantity": "50"},
    )

    response = await app_client.get(
        "/api/v1/inventory/movements",
        headers=store_auth_headers(user_a, store_a, membership_a),
    )

    assert response.status_code == 200
    assert response.json()["data"]["total"] == 0


async def test_cross_store_purchase_order_read_is_404(
    app_client, store_factory, product_factory
):
    user_a, store_a, membership_a = await store_factory()
    user_b, store_b, membership_b = await store_factory()
    headers_a = store_auth_headers(user_a, store_a, membership_a)
    supplier_id = await _create_supplier(app_client, headers_a)
    product = await product_factory(store_a.id)
    created = await app_client.post(
        "/api/v1/purchase-orders",
        headers=headers_a,
        json={
            "supplier_id": supplier_id,
            "items": [
                {"product_id": str(product.id), "quantity": "1", "unit_cost": "5.00"}
            ],
        },
    )
    po_id = created.json()["data"]["id"]

    response = await app_client.get(
        f"/api/v1/purchase-orders/{po_id}",
        headers=store_auth_headers(user_b, store_b, membership_b),
    )

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "PURCHASE_ORDER_NOT_FOUND"


async def test_cross_store_purchase_order_payment_is_404(
    app_client, store_factory, product_factory
):
    """Another store must not be able to move money on a PO it cannot see."""
    user_a, store_a, membership_a = await store_factory()
    user_b, store_b, membership_b = await store_factory()
    headers_a = store_auth_headers(user_a, store_a, membership_a)
    supplier_id = await _create_supplier(app_client, headers_a)
    product = await product_factory(store_a.id)
    created = await app_client.post(
        "/api/v1/purchase-orders",
        headers=headers_a,
        json={
            "supplier_id": supplier_id,
            "items": [
                {"product_id": str(product.id), "quantity": "1", "unit_cost": "5.00"}
            ],
        },
    )
    po_id = created.json()["data"]["id"]

    response = await app_client.post(
        f"/api/v1/purchase-orders/{po_id}/payments",
        headers=store_auth_headers(user_b, store_b, membership_b),
        json={"amount": "1.00"},
    )

    assert response.status_code == 404


async def test_manager_and_employee_are_blocked_from_purchase_order_writes(
    app_client, store_factory, add_store_member
):
    _, store, _ = await store_factory()

    for role in (Role.STORE_MANAGER, Role.STORE_EMPLOYEE):
        member_user, membership = await add_store_member(store.id, role)
        response = await app_client.post(
            "/api/v1/purchase-orders",
            headers=store_auth_headers(member_user, store, membership),
            json={
                "supplier_id": str(uuid.uuid4()),
                "items": [
                    {
                        "product_id": str(uuid.uuid4()),
                        "quantity": "1",
                        "unit_cost": "1.00",
                    }
                ],
            },
        )
        assert response.status_code == 403
        assert response.json()["error"]["code"] == "PERMISSION_DENIED"


async def test_employee_cannot_manage_suppliers(app_client, store_factory):
    user, store, membership = await store_factory(role=Role.STORE_EMPLOYEE)

    response = await app_client.post(
        "/api/v1/suppliers",
        headers=store_auth_headers(user, store, membership),
        json={"name": "Employee supplier"},
    )

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "PERMISSION_DENIED"
