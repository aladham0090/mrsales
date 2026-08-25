"""Supplier routes over the real HTTP layer + real Postgres.

Focus: the envelope shape (Section 20), auth gating, and the `store:manage`
write tier that excludes a MANAGER.
"""

from __future__ import annotations

import uuid

import pytest

from app.core.enums import Role
from tests.conftest import customer_auth_headers, store_auth_headers

pytestmark = pytest.mark.asyncio


async def test_list_suppliers_without_token_is_401(app_client):
    response = await app_client.get("/api/v1/suppliers")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "MISSING_CREDENTIALS"


async def test_customer_token_on_supplier_route_is_403(app_client, customer_factory):
    user, customer = await customer_factory()
    response = await app_client.get(
        "/api/v1/suppliers", headers=customer_auth_headers(user, customer)
    )
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "STORE_CONTEXT_REQUIRED"


async def test_supplier_crud_round_trip_over_http(app_client, store_factory):
    user, store, membership = await store_factory()
    headers = store_auth_headers(user, store, membership)

    created = await app_client.post(
        "/api/v1/suppliers",
        headers=headers,
        json={"name": "Acme Wholesale", "payment_terms_days": 30},
    )
    assert created.status_code == 201
    body = created.json()
    assert body["success"] is True
    assert body["data"]["name"] == "Acme Wholesale"
    supplier_id = body["data"]["id"]

    listed = await app_client.get("/api/v1/suppliers", headers=headers)
    assert listed.status_code == 200
    assert listed.json()["data"]["total"] == 1

    fetched = await app_client.get(
        f"/api/v1/suppliers/{supplier_id}", headers=headers
    )
    assert fetched.status_code == 200
    assert fetched.json()["data"]["payment_terms_days"] == 30

    patched = await app_client.patch(
        f"/api/v1/suppliers/{supplier_id}",
        headers=headers,
        json={"contact_person": "Ann"},
    )
    assert patched.status_code == 200
    assert patched.json()["data"]["contact_person"] == "Ann"

    deactivated = await app_client.post(
        f"/api/v1/suppliers/{supplier_id}/deactivate", headers=headers
    )
    assert deactivated.status_code == 200
    assert deactivated.json()["data"]["is_active"] is False


async def test_manager_cannot_create_a_supplier(app_client, store_factory):
    """`store:manage` excludes MANAGER, matching the existing table."""
    user, store, membership = await store_factory(role=Role.STORE_MANAGER)
    response = await app_client.post(
        "/api/v1/suppliers",
        headers=store_auth_headers(user, store, membership),
        json={"name": "Manager supplier"},
    )
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "PERMISSION_DENIED"


async def test_unknown_supplier_is_404(app_client, store_factory):
    user, store, membership = await store_factory()
    response = await app_client.get(
        f"/api/v1/suppliers/{uuid.uuid4()}",
        headers=store_auth_headers(user, store, membership),
    )
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "SUPPLIER_NOT_FOUND"


async def test_product_link_round_trip_over_http(
    app_client, store_factory, product_factory
):
    user, store, membership = await store_factory()
    headers = store_auth_headers(user, store, membership)
    product = await product_factory(store.id)
    created = await app_client.post(
        "/api/v1/suppliers", headers=headers, json={"name": "Acme"}
    )
    supplier_id = created.json()["data"]["id"]

    linked = await app_client.post(
        f"/api/v1/suppliers/{supplier_id}/products",
        headers=headers,
        json={
            "product_id": str(product.id),
            "cost_price": "42.50",
            "is_primary": True,
        },
    )
    assert linked.status_code == 201
    assert linked.json()["data"]["cost_price"] == "42.50"

    listed = await app_client.get(
        f"/api/v1/suppliers/{supplier_id}/products", headers=headers
    )
    assert listed.status_code == 200
    assert len(listed.json()["data"]) == 1

    unlinked = await app_client.delete(
        f"/api/v1/suppliers/{supplier_id}/products/{product.id}", headers=headers
    )
    assert unlinked.status_code == 200
    assert unlinked.json()["success"] is True


async def test_supplier_payload_rejects_unknown_fields(app_client, store_factory):
    user, store, membership = await store_factory()
    response = await app_client.post(
        "/api/v1/suppliers",
        headers=store_auth_headers(user, store, membership),
        json={"name": "Acme", "store_id": str(uuid.uuid4())},
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"
