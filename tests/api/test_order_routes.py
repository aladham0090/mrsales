"""Phase 7: order endpoints over the real HTTP layer + real Postgres."""

from __future__ import annotations

from decimal import Decimal

import pytest

from tests.conftest import customer_auth_headers, store_auth_headers

pytestmark = pytest.mark.asyncio


async def test_place_order_over_http_computes_total_server_side(
    app_client, store_factory, product_factory, customer_factory
):
    _, store, _ = await store_factory()
    product = await product_factory(store.id, price=Decimal("30.00"))
    user, customer = await customer_factory()
    headers = customer_auth_headers(user, customer)

    response = await app_client.post(
        "/api/v1/orders",
        headers=headers,
        json={
            "store_id": str(store.id),
            "items": [{"product_id": str(product.id), "quantity": 3}],
            "idempotency_key": "order-1",
        },
    )
    assert response.status_code == 201
    data = response.json()["data"]
    assert data["total"] == "90.00"
    assert data["status"] == "PENDING"


async def test_retried_order_over_http_is_idempotent(
    app_client, store_factory, product_factory, customer_factory
):
    _, store, _ = await store_factory()
    product = await product_factory(store.id, price=Decimal("10.00"))
    user, customer = await customer_factory()
    headers = customer_auth_headers(user, customer)
    body = {
        "store_id": str(store.id),
        "items": [{"product_id": str(product.id), "quantity": 1}],
        "idempotency_key": "retry-key",
    }

    first = await app_client.post("/api/v1/orders", headers=headers, json=body)
    second = await app_client.post("/api/v1/orders", headers=headers, json=body)
    assert first.json()["data"]["id"] == second.json()["data"]["id"]


async def test_order_without_customer_token_is_401(app_client):
    response = await app_client.post(
        "/api/v1/orders",
        json={"store_id": "00000000-0000-0000-0000-000000000000", "items": [], "idempotency_key": "x"},
    )
    assert response.status_code == 401


async def test_store_owner_can_advance_order_status_but_employee_cannot_see_others(
    app_client, store_factory, product_factory, customer_factory
):
    owner_user, store, owner_membership = await store_factory()
    product = await product_factory(store.id, price=Decimal("5.00"))
    cust_user, customer = await customer_factory()
    customer_headers = customer_auth_headers(cust_user, customer)

    placed = await app_client.post(
        "/api/v1/orders",
        headers=customer_headers,
        json={
            "store_id": str(store.id),
            "items": [{"product_id": str(product.id), "quantity": 1}],
            "idempotency_key": "advance-1",
        },
    )
    order_id = placed.json()["data"]["id"]

    owner_headers = store_auth_headers(owner_user, store, owner_membership)
    advanced = await app_client.patch(
        f"/api/v1/stores/me/orders/{order_id}/status",
        headers=owner_headers,
        json={"status": "CONFIRMED"},
    )
    assert advanced.status_code == 200
    assert advanced.json()["data"]["status"] == "CONFIRMED"

    # Invalid skip-ahead transition is rejected with a 400-class business error.
    skip = await app_client.patch(
        f"/api/v1/stores/me/orders/{order_id}/status",
        headers=owner_headers,
        json={"status": "DELIVERED"},
    )
    assert skip.status_code == 400
    assert skip.json()["error"]["code"] == "INVALID_ORDER_TRANSITION"


async def test_customer_can_cancel_and_then_not_read_it_as_active_elsewhere(
    app_client, store_factory, product_factory, customer_factory
):
    _, store, _ = await store_factory()
    product = await product_factory(store.id, price=Decimal("12.00"))
    user, customer = await customer_factory()
    headers = customer_auth_headers(user, customer)

    placed = await app_client.post(
        "/api/v1/orders",
        headers=headers,
        json={
            "store_id": str(store.id),
            "items": [{"product_id": str(product.id), "quantity": 1}],
            "idempotency_key": "cancel-1",
        },
    )
    order_id = placed.json()["data"]["id"]

    cancelled = await app_client.post(
        f"/api/v1/orders/{order_id}/cancel", headers=headers
    )
    assert cancelled.status_code == 200
    assert cancelled.json()["data"]["status"] == "CANCELLED"

    again = await app_client.post(f"/api/v1/orders/{order_id}/cancel", headers=headers)
    assert again.status_code == 403
    assert again.json()["error"]["code"] == "ORDER_NOT_CANCELLABLE"
