"""Phase 8: chat/subscription/report endpoints over the real HTTP layer."""

from __future__ import annotations

from decimal import Decimal

import pytest

from tests.conftest import customer_auth_headers, store_auth_headers

pytestmark = pytest.mark.asyncio


# --- chat --------------------------------------------------------------


async def test_chat_session_lifecycle_over_http(app_client, customer_factory):
    user, customer = await customer_factory()
    headers = customer_auth_headers(user, customer)

    started = await app_client.post("/api/v1/chat/sessions", headers=headers)
    assert started.status_code == 201
    session_id = started.json()["data"]["id"]

    sent = await app_client.post(
        f"/api/v1/chat/sessions/{session_id}/messages",
        headers=headers,
        json={"content": "Do you have running shoes?"},
    )
    assert sent.status_code == 201
    assert sent.json()["data"]["sender_type"] == "CUSTOMER"

    messages = await app_client.get(
        f"/api/v1/chat/sessions/{session_id}/messages", headers=headers
    )
    assert messages.status_code == 200
    assert len(messages.json()["data"]) == 1

    ended = await app_client.post(
        f"/api/v1/chat/sessions/{session_id}/end", headers=headers
    )
    assert ended.status_code == 200

    after_end = await app_client.post(
        f"/api/v1/chat/sessions/{session_id}/messages",
        headers=headers,
        json={"content": "Hello?"},
    )
    assert after_end.status_code == 400
    assert after_end.json()["error"]["code"] == "CHAT_SESSION_NOT_ACTIVE"


async def test_chat_session_without_token_is_401(app_client):
    response = await app_client.post("/api/v1/chat/sessions")
    assert response.status_code == 401


async def test_customer_cannot_read_another_customers_session_over_http(
    app_client, customer_factory
):
    owner_user, owner_customer = await customer_factory()
    other_user, other_customer = await customer_factory()

    started = await app_client.post(
        "/api/v1/chat/sessions", headers=customer_auth_headers(owner_user, owner_customer)
    )
    session_id = started.json()["data"]["id"]

    response = await app_client.get(
        f"/api/v1/chat/sessions/{session_id}",
        headers=customer_auth_headers(other_user, other_customer),
    )
    assert response.status_code == 404


# --- subscriptions -------------------------------------------------------


async def test_subscribe_and_view_current_subscription_over_http(
    app_client, store_factory, subscription_plan_factory
):
    user, store, membership = await store_factory()
    await subscription_plan_factory(code="pro", price=Decimal("250.00"))
    headers = store_auth_headers(user, store, membership)

    subscribed = await app_client.post(
        "/api/v1/subscriptions", headers=headers, json={"plan_code": "pro"}
    )
    assert subscribed.status_code == 200
    assert subscribed.json()["data"]["status"] == "TRIALING"

    current = await app_client.get("/api/v1/subscriptions/current", headers=headers)
    assert current.status_code == 200
    assert current.json()["data"] is not None


async def test_employee_cannot_manage_subscription(app_client, store_factory, subscription_plan_factory):
    from app.core.enums import Role

    user, store, membership = await store_factory(role=Role.STORE_EMPLOYEE)
    await subscription_plan_factory(code="pro")
    headers = store_auth_headers(user, store, membership)

    response = await app_client.post(
        "/api/v1/subscriptions", headers=headers, json={"plan_code": "pro"}
    )
    assert response.status_code == 403


# --- reports -------------------------------------------------------------


async def test_sales_report_requires_report_permission(app_client, store_factory):
    from app.core.enums import Role

    user, store, membership = await store_factory(role=Role.STORE_EMPLOYEE)
    headers = store_auth_headers(user, store, membership)

    response = await app_client.get("/api/v1/reports/sales", headers=headers)
    assert response.status_code == 403


async def test_sales_report_over_http(
    app_client, store_factory, product_factory, customer_factory
):
    user, store, membership = await store_factory()
    product = await product_factory(store.id, price=Decimal("20.00"))
    cust_user, customer = await customer_factory()

    placed = await app_client.post(
        "/api/v1/orders",
        headers=customer_auth_headers(cust_user, customer),
        json={
            "store_id": str(store.id),
            "items": [{"product_id": str(product.id), "quantity": 1}],
            "idempotency_key": "report-http-1",
        },
    )
    order_id = placed.json()["data"]["id"]

    owner_headers = store_auth_headers(user, store, membership)
    await app_client.patch(
        f"/api/v1/stores/me/orders/{order_id}/status",
        headers=owner_headers,
        json={"status": "CONFIRMED"},
    )

    report = await app_client.get("/api/v1/reports/sales", headers=owner_headers)
    assert report.status_code == 200
    data = report.json()["data"]
    assert data["summary"]["order_count"] == 1
    assert data["summary"]["revenue"] == "20.00"
