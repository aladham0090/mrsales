"""POS shift routes over the real HTTP layer + real Postgres (V1.0.0.5).

Focus: auth gating (role before tier), the open -> current -> close happy
path with the report snapshot, and that an employee can read only their own
shift report while a manager (report:read) can read any.
"""

from __future__ import annotations

import uuid
from decimal import Decimal

import pytest

from app.core.enums import Role
from tests.conftest import customer_auth_headers, store_auth_headers

pytestmark = pytest.mark.asyncio

_BASE = "/api/v1/stores/me/pos-shifts"


async def test_shift_requires_a_store_session(app_client, customer_factory):
    user, customer = await customer_factory()
    r = await app_client.get(
        f"{_BASE}/current", headers=customer_auth_headers(user, customer)
    )
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "STORE_CONTEXT_REQUIRED"


async def test_free_tier_store_is_blocked_from_shifts(app_client, store_factory):
    user, store, membership = await store_factory(role=Role.STORE_EMPLOYEE)
    r = await app_client.post(
        _BASE, headers=store_auth_headers(user, store, membership)
    )
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "SUBSCRIPTION_REQUIRED"


async def test_delivery_agent_role_cannot_manage_shifts(
    app_client, store_factory, paid_subscription_factory, add_store_member
):
    _, store, _ = await store_factory()
    await paid_subscription_factory(store.id)
    agent_user, agent = await add_store_member(
        store.id, Role.STORE_DELIVERY_AGENT
    )
    r = await app_client.post(
        _BASE, headers=store_auth_headers(agent_user, store, agent)
    )
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "PERMISSION_DENIED"


async def test_open_current_close_happy_path(
    app_client, store_factory, paid_subscription_factory, product_factory
):
    user, store, membership = await store_factory(role=Role.STORE_EMPLOYEE)
    await paid_subscription_factory(store.id)
    headers = store_auth_headers(user, store, membership)
    pid = str(
        (
            await product_factory(
                store.id,
                name="Widget",
                price=Decimal("100.00"),
                stock_quantity=Decimal("20"),
            )
        ).id
    )

    # Nothing open yet.
    r = await app_client.get(f"{_BASE}/current", headers=headers)
    assert r.status_code == 200
    assert r.json()["data"] is None

    # Open.
    r = await app_client.post(_BASE, headers=headers)
    assert r.status_code == 201
    shift_id = r.json()["data"]["id"]
    assert r.json()["data"]["status"] == "RUNNING"

    # Re-open is rejected.
    r = await app_client.post(_BASE, headers=headers)
    assert r.status_code == 400
    assert r.json()["error"]["code"] == "POS_SHIFT_ALREADY_OPEN"

    # Ring up a cash sale — it should land in the shift.
    r = await app_client.post(
        "/api/v1/stores/me/pos-orders",
        headers=headers,
        json={
            "items": [{"product_id": pid, "quantity": 2}],
            "payment_method": "CASH",
            "idempotency_key": uuid.uuid4().hex,
        },
    )
    assert r.status_code == 201

    # Close and check the snapshot.
    r = await app_client.post(f"{_BASE}/{shift_id}/close", headers=headers)
    assert r.status_code == 200
    body = r.json()["data"]
    assert body["status"] == "ENDED"
    assert body["ended_at"] is not None
    assert body["orders_total"] == 1
    assert body["orders_completed"] == 1
    assert body["orders_voided"] == 0
    assert Decimal(body["gross_sales"]) == Decimal("200.00")
    assert Decimal(body["net_sales"]) == Decimal("200.00")


async def test_employee_reads_only_own_report_manager_reads_any(
    app_client, store_factory, paid_subscription_factory, add_store_member
):
    owner_user, store, owner_membership = await store_factory()
    await paid_subscription_factory(store.id)
    manager_user, manager = await add_store_member(
        store.id, Role.STORE_MANAGER
    )
    e1_user, e1 = await add_store_member(store.id, Role.STORE_EMPLOYEE)
    e2_user, e2 = await add_store_member(store.id, Role.STORE_EMPLOYEE)

    r = await app_client.post(
        _BASE, headers=store_auth_headers(e1_user, store, e1)
    )
    assert r.status_code == 201
    shift_id = r.json()["data"]["id"]

    # The shift owner can read it.
    r = await app_client.get(
        f"{_BASE}/{shift_id}/report",
        headers=store_auth_headers(e1_user, store, e1),
    )
    assert r.status_code == 200
    assert r.json()["data"]["employee_name"] == e1_user.email

    # A different employee cannot.
    r = await app_client.get(
        f"{_BASE}/{shift_id}/report",
        headers=store_auth_headers(e2_user, store, e2),
    )
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "POS_SHIFT_REPORT_FORBIDDEN"

    # A manager (report:read) can.
    r = await app_client.get(
        f"{_BASE}/{shift_id}/report",
        headers=store_auth_headers(manager_user, store, manager),
    )
    assert r.status_code == 200

    # The manager can also list every shift.
    r = await app_client.get(
        _BASE, headers=store_auth_headers(manager_user, store, manager)
    )
    assert r.status_code == 200
    assert r.json()["data"]["total"] >= 1

    # A plain employee cannot list.
    r = await app_client.get(
        _BASE, headers=store_auth_headers(e2_user, store, e2)
    )
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "PERMISSION_DENIED"
