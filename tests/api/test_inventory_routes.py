"""Inventory routes over the real HTTP layer + real Postgres."""

from __future__ import annotations

import uuid
from decimal import Decimal

import pytest

from app.core.enums import Role
from tests.conftest import customer_auth_headers, store_auth_headers

pytestmark = pytest.mark.asyncio


async def test_adjust_stock_over_http(app_client, store_factory, product_factory):
    user, store, membership = await store_factory()
    headers = store_auth_headers(user, store, membership)
    product = await product_factory(store.id, stock_quantity=Decimal("5"))

    response = await app_client.post(
        f"/api/v1/inventory/products/{product.id}/adjust",
        headers=headers,
        json={"new_quantity": "20", "reason_note": "stock take"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["success"] is True
    assert Decimal(body["data"]["stock_quantity"]) == Decimal("20.000")


async def test_movement_ledger_lists_the_adjustment(
    app_client, store_factory, product_factory
):
    user, store, membership = await store_factory()
    headers = store_auth_headers(user, store, membership)
    product = await product_factory(store.id, stock_quantity=Decimal("5"))
    await app_client.post(
        f"/api/v1/inventory/products/{product.id}/adjust",
        headers=headers,
        json={"new_quantity": "8"},
    )

    response = await app_client.get(
        "/api/v1/inventory/movements",
        headers=headers,
        params={"product_id": str(product.id)},
    )

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["total"] == 1
    assert data["items"][0]["reason"] == "MANUAL_ADJUSTMENT"
    assert Decimal(data["items"][0]["quantity_delta"]) == Decimal("3.000")


async def test_employee_cannot_adjust_stock(app_client, store_factory, product_factory):
    """`inventory:adjust` matches the product:write tier, which excludes EMPLOYEE."""
    user, store, membership = await store_factory(role=Role.STORE_EMPLOYEE)
    product = await product_factory(store.id)

    response = await app_client.post(
        f"/api/v1/inventory/products/{product.id}/adjust",
        headers=store_auth_headers(user, store, membership),
        json={"new_quantity": "10"},
    )

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "PERMISSION_DENIED"


async def test_manager_can_adjust_stock(app_client, store_factory, product_factory):
    user, store, membership = await store_factory(role=Role.STORE_MANAGER)
    product = await product_factory(store.id)

    response = await app_client.post(
        f"/api/v1/inventory/products/{product.id}/adjust",
        headers=store_auth_headers(user, store, membership),
        json={"new_quantity": "10"},
    )

    assert response.status_code == 200


async def test_employee_can_read_the_movement_ledger(app_client, store_factory):
    user, store, membership = await store_factory(role=Role.STORE_EMPLOYEE)

    response = await app_client.get(
        "/api/v1/inventory/movements",
        headers=store_auth_headers(user, store, membership),
    )

    assert response.status_code == 200
    assert response.json()["data"]["total"] == 0


async def test_negative_adjustment_is_rejected(
    app_client, store_factory, product_factory
):
    user, store, membership = await store_factory()
    product = await product_factory(store.id)

    response = await app_client.post(
        f"/api/v1/inventory/products/{product.id}/adjust",
        headers=store_auth_headers(user, store, membership),
        json={"new_quantity": "-5"},
    )

    assert response.status_code == 422


async def test_out_of_stock_order_returns_the_documented_error_code(
    app_client, store_factory, product_factory, customer_factory
):
    _, store, _ = await store_factory()
    product = await product_factory(store.id, stock_quantity=Decimal("1"))
    user, customer = await customer_factory()

    response = await app_client.post(
        "/api/v1/orders",
        headers=customer_auth_headers(user, customer),
        json={
            "store_id": str(store.id),
            "items": [{"product_id": str(product.id), "quantity": 5}],
            "idempotency_key": uuid.uuid4().hex,
        },
    )

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "PRODUCT_OUT_OF_STOCK"


async def test_customer_token_rejected_on_inventory_routes(
    app_client, customer_factory
):
    user, customer = await customer_factory()

    response = await app_client.get(
        "/api/v1/inventory/movements", headers=customer_auth_headers(user, customer)
    )

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "STORE_CONTEXT_REQUIRED"
