"""Phase 8: chat/subscription/report endpoints over the real HTTP layer."""

from __future__ import annotations

from decimal import Decimal

import pytest

from tests.conftest import customer_auth_headers, store_auth_headers, store_auth_token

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
    assert subscribed.json()["data"]["plan_code"] == "pro"
    assert subscribed.json()["data"]["plan_name"] == "Basic"
    assert subscribed.json()["data"]["plan_price"] == "250.00"

    current = await app_client.get("/api/v1/subscriptions/current", headers=headers)
    assert current.status_code == 200
    assert current.json()["data"] is not None
    assert current.json()["data"]["plan_code"] == "pro"


async def test_list_subscription_plans_over_http(app_client, subscription_plan_factory):
    await subscription_plan_factory(code="basic-catalogue", price=Decimal("100.00"))
    await subscription_plan_factory(code="pro-catalogue", price=Decimal("500.00"))

    response = await app_client.get("/api/v1/subscriptions/plans")

    assert response.status_code == 200
    codes = {p["code"] for p in response.json()["data"]}
    assert {"basic-catalogue", "pro-catalogue"} <= codes


async def test_subscribing_to_an_unknown_plan_is_404(app_client, store_factory):
    user, store, membership = await store_factory()
    headers = store_auth_headers(user, store, membership)

    response = await app_client.post(
        "/api/v1/subscriptions", headers=headers, json={"plan_code": "does-not-exist"}
    )

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "SUBSCRIPTION_PLAN_NOT_FOUND"


async def test_subscribing_while_already_subscribed_is_rejected(
    app_client, store_factory, subscription_plan_factory
):
    user, store, membership = await store_factory()
    await subscription_plan_factory(code="pro")
    await subscription_plan_factory(code="max")
    headers = store_auth_headers(user, store, membership)

    first = await app_client.post(
        "/api/v1/subscriptions", headers=headers, json={"plan_code": "pro"}
    )
    assert first.status_code == 200

    second = await app_client.post(
        "/api/v1/subscriptions", headers=headers, json={"plan_code": "max"}
    )
    assert second.status_code == 400
    assert second.json()["error"]["code"] == "SUBSCRIPTION_ALREADY_ACTIVE"


async def test_cancel_and_list_subscription_history_over_http(
    app_client, store_factory, subscription_plan_factory
):
    user, store, membership = await store_factory()
    await subscription_plan_factory(code="pro")
    headers = store_auth_headers(user, store, membership)

    subscribed = await app_client.post(
        "/api/v1/subscriptions", headers=headers, json={"plan_code": "pro"}
    )
    subscription_id = subscribed.json()["data"]["id"]

    cancelled = await app_client.post(
        f"/api/v1/subscriptions/{subscription_id}/cancel", headers=headers
    )
    assert cancelled.status_code == 200
    assert cancelled.json()["data"]["status"] == "CANCELLED"

    again = await app_client.post(
        f"/api/v1/subscriptions/{subscription_id}/cancel", headers=headers
    )
    assert again.status_code == 400
    assert again.json()["error"]["code"] == "SUBSCRIPTION_ALREADY_ENDED"

    history = await app_client.get("/api/v1/subscriptions", headers=headers)
    assert history.status_code == 200
    assert len(history.json()["data"]) == 1
    assert history.json()["data"][0]["status"] == "CANCELLED"

    current = await app_client.get("/api/v1/subscriptions/current", headers=headers)
    assert current.json()["data"] is None


async def test_subscription_history_is_scoped_to_the_callers_store(
    app_client, store_factory, subscription_plan_factory
):
    user_a, store_a, membership_a = await store_factory()
    user_b, store_b, membership_b = await store_factory()
    await subscription_plan_factory(code="pro")

    await app_client.post(
        "/api/v1/subscriptions",
        headers=store_auth_headers(user_b, store_b, membership_b),
        json={"plan_code": "pro"},
    )

    history = await app_client.get(
        "/api/v1/subscriptions", headers=store_auth_headers(user_a, store_a, membership_a)
    )
    assert history.status_code == 200
    assert history.json()["data"] == []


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


async def test_sales_timeseries_over_http(
    app_client, store_factory, product_factory, customer_factory
):
    user, store, membership = await store_factory()
    product = await product_factory(store.id, price=Decimal("30.00"))
    cust_user, customer = await customer_factory()

    placed = await app_client.post(
        "/api/v1/orders",
        headers=customer_auth_headers(cust_user, customer),
        json={
            "store_id": str(store.id),
            "items": [{"product_id": str(product.id), "quantity": 1}],
            "idempotency_key": "timeseries-http-1",
        },
    )
    order_id = placed.json()["data"]["id"]

    owner_headers = store_auth_headers(user, store, membership)
    await app_client.patch(
        f"/api/v1/stores/me/orders/{order_id}/status",
        headers=owner_headers,
        json={"status": "CONFIRMED"},
    )

    response = await app_client.get(
        "/api/v1/reports/sales/timeseries", headers=owner_headers
    )
    assert response.status_code == 200
    points = response.json()["data"]["points"]
    assert len(points) == 31
    assert sum(Decimal(p["revenue"]) for p in points) == Decimal("30.00")


async def test_sales_timeseries_requires_report_permission(app_client, store_factory):
    from app.core.enums import Role

    user, store, membership = await store_factory(role=Role.STORE_EMPLOYEE)
    headers = store_auth_headers(user, store, membership)

    response = await app_client.get(
        "/api/v1/reports/sales/timeseries", headers=headers
    )
    assert response.status_code == 403


async def test_export_orders_csv_over_http(
    app_client, store_factory, product_factory, customer_factory
):
    user, store, membership = await store_factory()
    product = await product_factory(store.id, price=Decimal("12.50"))
    cust_user, customer = await customer_factory()

    placed = await app_client.post(
        "/api/v1/orders",
        headers=customer_auth_headers(cust_user, customer),
        json={
            "store_id": str(store.id),
            "items": [{"product_id": str(product.id), "quantity": 2}],
            "idempotency_key": "export-http-1",
        },
    )
    order_id = placed.json()["data"]["id"]

    owner_headers = store_auth_headers(user, store, membership)
    response = await app_client.get(
        "/api/v1/reports/export/orders.csv", headers=owner_headers
    )
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/csv")
    body = response.text
    assert order_id in body
    assert product.name in body


async def test_export_orders_csv_requires_report_permission(app_client, store_factory):
    from app.core.enums import Role

    user, store, membership = await store_factory(role=Role.STORE_EMPLOYEE)
    headers = store_auth_headers(user, store, membership)

    response = await app_client.get(
        "/api/v1/reports/export/orders.csv", headers=headers
    )
    assert response.status_code == 403


async def test_export_orders_csv_accepts_query_param_token(
    app_client, store_factory, product_factory, customer_factory
):
    """The export route is opened as a plain browser navigation, which can't
    set an Authorization header - it must also accept ?access_token=."""
    user, store, membership = await store_factory()
    product = await product_factory(store.id, price=Decimal("9.00"))
    cust_user, customer = await customer_factory()

    await app_client.post(
        "/api/v1/orders",
        headers=customer_auth_headers(cust_user, customer),
        json={
            "store_id": str(store.id),
            "items": [{"product_id": str(product.id), "quantity": 1}],
            "idempotency_key": "export-query-token-1",
        },
    )

    token = store_auth_token(user, store, membership)
    response = await app_client.get(
        f"/api/v1/reports/export/orders.csv?access_token={token}"
    )
    assert response.status_code == 200
    assert product.name in response.text


async def test_export_orders_csv_query_param_token_still_checks_permission(
    app_client, store_factory
):
    from app.core.enums import Role

    user, store, membership = await store_factory(role=Role.STORE_EMPLOYEE)
    token = store_auth_token(user, store, membership)

    response = await app_client.get(
        f"/api/v1/reports/export/orders.csv?access_token={token}"
    )
    assert response.status_code == 403
