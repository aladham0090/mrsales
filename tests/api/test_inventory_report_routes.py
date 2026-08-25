"""Inventory/supplier report routes over the real HTTP layer + real Postgres.

Includes the route-ordering trap the existing suite watches for: a literal
segment like `/export/inventory.csv` must not be swallowed by a `/{id}` route.
"""

from __future__ import annotations

import uuid
from decimal import Decimal

import pytest

from app.core.enums import Role
from tests.conftest import (
    customer_auth_headers,
    store_auth_headers,
    store_auth_token,
)

pytestmark = pytest.mark.asyncio


async def test_inventory_dashboard_over_http(
    app_client, store_factory, product_factory
):
    user, store, membership = await store_factory()
    await product_factory(
        store.id, name="Low", stock_quantity=Decimal("1"), low_stock_threshold=Decimal("5")
    )

    response = await app_client.get(
        "/api/v1/reports/inventory",
        headers=store_auth_headers(user, store, membership),
    )

    assert response.status_code == 200
    body = response.json()
    assert body["success"] is True
    assert body["data"]["summary"]["low_stock_count"] == 1
    assert body["data"]["attention_products"][0]["product_name"] == "Low"


async def test_supplier_spend_over_http(app_client, store_factory):
    user, store, membership = await store_factory()

    response = await app_client.get(
        "/api/v1/reports/suppliers",
        headers=store_auth_headers(user, store, membership),
    )

    assert response.status_code == 200
    body = response.json()
    assert body["data"]["purchase_order_count"] == 0
    assert body["data"]["outstanding"] == []


async def test_units_sold_over_http(app_client, store_factory, product_factory):
    user, store, membership = await store_factory()
    product = await product_factory(store.id, stock_quantity=Decimal("10"))

    response = await app_client.get(
        f"/api/v1/reports/inventory/products/{product.id}/units-sold",
        headers=store_auth_headers(user, store, membership),
    )

    assert response.status_code == 200
    assert response.json()["data"]["units_sold"] == 0
    assert response.json()["data"]["product_id"] == str(product.id)


async def test_stock_movement_history_over_http(
    app_client, store_factory, product_factory
):
    user, store, membership = await store_factory()
    headers = store_auth_headers(user, store, membership)
    product = await product_factory(store.id, stock_quantity=Decimal("0"))
    await app_client.post(
        f"/api/v1/inventory/products/{product.id}/adjust",
        headers=headers,
        json={"new_quantity": "7"},
    )

    response = await app_client.get(
        f"/api/v1/reports/stock-movements/{product.id}", headers=headers
    )

    assert response.status_code == 200
    data = response.json()["data"]
    assert Decimal(data["current_quantity"]) == Decimal("7.000")
    assert len(data["movements"]) == 1


async def test_inventory_csv_export_over_http(
    app_client, store_factory, product_factory
):
    user, store, membership = await store_factory()
    await product_factory(store.id, name="Exported")

    response = await app_client.get(
        "/api/v1/reports/export/inventory.csv",
        headers=store_auth_headers(user, store, membership),
    )

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/csv")
    assert "attachment" in response.headers["content-disposition"]
    assert "inventory.csv" in response.headers["content-disposition"]
    assert "Exported" in response.text


async def test_purchase_orders_csv_export_over_http(app_client, store_factory):
    user, store, membership = await store_factory()

    response = await app_client.get(
        "/api/v1/reports/export/purchase-orders.csv",
        headers=store_auth_headers(user, store, membership),
    )

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/csv")
    assert response.text.startswith("purchase_order_id,po_number")


async def test_csv_exports_accept_a_query_param_token(
    app_client, store_factory, product_factory
):
    """These routes are opened as a plain browser navigation, which cannot set
    an Authorization header."""
    user, store, membership = await store_factory()
    await product_factory(store.id, name="Exported")
    token = store_auth_token(user, store, membership)

    for path in ("inventory.csv", "purchase-orders.csv"):
        response = await app_client.get(
            f"/api/v1/reports/export/{path}", params={"access_token": token}
        )
        assert response.status_code == 200


async def test_csv_export_without_any_token_is_401(app_client):
    response = await app_client.get("/api/v1/reports/export/inventory.csv")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "MISSING_CREDENTIALS"


async def test_employee_cannot_read_reports(app_client, store_factory):
    """`report:read` is the OWNER/MANAGER tier, unchanged by this module."""
    user, store, membership = await store_factory(role=Role.STORE_EMPLOYEE)

    response = await app_client.get(
        "/api/v1/reports/inventory",
        headers=store_auth_headers(user, store, membership),
    )

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "PERMISSION_DENIED"


async def test_customer_token_rejected_on_report_routes(app_client, customer_factory):
    user, customer = await customer_factory()

    response = await app_client.get(
        "/api/v1/reports/inventory", headers=customer_auth_headers(user, customer)
    )

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "STORE_CONTEXT_REQUIRED"


async def test_units_sold_for_unknown_product_is_404(app_client, store_factory):
    user, store, membership = await store_factory()

    response = await app_client.get(
        f"/api/v1/reports/inventory/products/{uuid.uuid4()}/units-sold",
        headers=store_auth_headers(user, store, membership),
    )

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "PRODUCT_NOT_FOUND"
