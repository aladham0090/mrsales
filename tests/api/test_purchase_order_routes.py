"""Purchase order routes over the real HTTP layer + real Postgres."""

from __future__ import annotations

import uuid
from decimal import Decimal

import pytest

from app.core.enums import Role
from tests.conftest import customer_auth_headers, store_auth_headers

pytestmark = pytest.mark.asyncio


async def _supplier_id(app_client, headers) -> str:
    response = await app_client.post(
        "/api/v1/suppliers", headers=headers, json={"name": "Acme"}
    )
    return response.json()["data"]["id"]


async def _draft(app_client, headers, supplier_id, product_id, *, quantity="10"):
    return await app_client.post(
        "/api/v1/purchase-orders",
        headers=headers,
        json={
            "supplier_id": supplier_id,
            "items": [
                {
                    "product_id": str(product_id),
                    "quantity": quantity,
                    "unit_cost": "10.00",
                }
            ],
        },
    )


async def test_purchase_order_lifecycle_over_http(
    app_client, store_factory, product_factory
):
    user, store, membership = await store_factory()
    headers = store_auth_headers(user, store, membership)
    product = await product_factory(store.id, stock_quantity=Decimal("0"))
    supplier_id = await _supplier_id(app_client, headers)

    created = await _draft(app_client, headers, supplier_id, product.id)
    assert created.status_code == 201
    body = created.json()
    assert body["success"] is True
    assert body["data"]["total_cost"] == "100.00"
    assert body["data"]["status"] == "DRAFT"
    po_id = body["data"]["id"]
    item_id = body["data"]["items"][0]["id"]

    sent = await app_client.post(
        f"/api/v1/purchase-orders/{po_id}/send", headers=headers
    )
    assert sent.status_code == 200
    assert sent.json()["data"]["status"] == "SENT"

    received = await app_client.post(
        f"/api/v1/purchase-orders/{po_id}/receive",
        headers=headers,
        json={"lines": [{"item_id": item_id, "quantity_received_now": "10"}]},
    )
    assert received.status_code == 200
    assert received.json()["data"]["status"] == "RECEIVED"

    paid = await app_client.post(
        f"/api/v1/purchase-orders/{po_id}/payments",
        headers=headers,
        json={"amount": "100.00", "method": "bank transfer"},
    )
    assert paid.status_code == 201
    assert paid.json()["data"]["payment_status"] == "PAID"
    assert paid.json()["data"]["remaining_amount"] == "0.00"

    ledger = await app_client.get(
        f"/api/v1/purchase-orders/{po_id}/payments", headers=headers
    )
    assert ledger.status_code == 200
    assert len(ledger.json()["data"]) == 1


async def test_list_and_filter_purchase_orders(
    app_client, store_factory, product_factory
):
    user, store, membership = await store_factory()
    headers = store_auth_headers(user, store, membership)
    product = await product_factory(store.id)
    supplier_id = await _supplier_id(app_client, headers)
    await _draft(app_client, headers, supplier_id, product.id)

    listed = await app_client.get("/api/v1/purchase-orders", headers=headers)
    assert listed.status_code == 200
    assert listed.json()["data"]["total"] == 1

    filtered = await app_client.get(
        "/api/v1/purchase-orders", headers=headers, params={"po_status": "SENT"}
    )
    assert filtered.json()["data"]["total"] == 0


async def test_overpayment_over_http_is_409(
    app_client, store_factory, product_factory
):
    user, store, membership = await store_factory()
    headers = store_auth_headers(user, store, membership)
    product = await product_factory(store.id)
    supplier_id = await _supplier_id(app_client, headers)
    created = await _draft(app_client, headers, supplier_id, product.id)
    po_id = created.json()["data"]["id"]

    response = await app_client.post(
        f"/api/v1/purchase-orders/{po_id}/payments",
        headers=headers,
        json={"amount": "100.01"},
    )

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "PAYMENT_EXCEEDS_REMAINING"


async def test_manager_cannot_create_a_purchase_order(
    app_client, store_factory, add_store_member, product_factory
):
    """`purchase_order:manage` is OWNER-only: purchasing commits money."""
    owner, store, owner_membership = await store_factory()
    owner_headers = store_auth_headers(owner, store, owner_membership)
    supplier_id = await _supplier_id(app_client, owner_headers)
    product = await product_factory(store.id)

    manager_user, manager_membership = await add_store_member(
        store.id, Role.STORE_MANAGER
    )
    response = await _draft(
        app_client,
        store_auth_headers(manager_user, store, manager_membership),
        supplier_id,
        product.id,
    )

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "PERMISSION_DENIED"


async def test_employee_can_read_but_not_manage_purchase_orders(
    app_client, store_factory, add_store_member, product_factory
):
    owner, store, owner_membership = await store_factory()
    owner_headers = store_auth_headers(owner, store, owner_membership)
    supplier_id = await _supplier_id(app_client, owner_headers)
    product = await product_factory(store.id)
    await _draft(app_client, owner_headers, supplier_id, product.id)

    employee_user, employee_membership = await add_store_member(
        store.id, Role.STORE_EMPLOYEE
    )
    employee_headers = store_auth_headers(employee_user, store, employee_membership)

    listed = await app_client.get("/api/v1/purchase-orders", headers=employee_headers)
    assert listed.status_code == 200
    assert listed.json()["data"]["total"] == 1

    blocked = await _draft(app_client, employee_headers, supplier_id, product.id)
    assert blocked.status_code == 403
    assert blocked.json()["error"]["code"] == "PERMISSION_DENIED"


async def test_customer_token_rejected_on_purchase_order_routes(
    app_client, customer_factory
):
    user, customer = await customer_factory()

    response = await app_client.get(
        "/api/v1/purchase-orders", headers=customer_auth_headers(user, customer)
    )

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "STORE_CONTEXT_REQUIRED"


async def test_unknown_purchase_order_is_404(app_client, store_factory):
    user, store, membership = await store_factory()

    response = await app_client.get(
        f"/api/v1/purchase-orders/{uuid.uuid4()}",
        headers=store_auth_headers(user, store, membership),
    )

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "PURCHASE_ORDER_NOT_FOUND"


async def test_client_cannot_smuggle_a_total(
    app_client, store_factory, product_factory
):
    """Totals are recomputed server-side; the schema forbids extra fields."""
    user, store, membership = await store_factory()
    headers = store_auth_headers(user, store, membership)
    product = await product_factory(store.id)
    supplier_id = await _supplier_id(app_client, headers)

    response = await app_client.post(
        "/api/v1/purchase-orders",
        headers=headers,
        json={
            "supplier_id": supplier_id,
            "items": [
                {"product_id": str(product.id), "quantity": "2", "unit_cost": "10.00"}
            ],
            "total_cost": "1.00",
        },
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"
