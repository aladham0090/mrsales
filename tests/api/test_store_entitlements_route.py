"""GET /stores/me/entitlements over the real HTTP layer.

The client calls this on store login to know which drawer tiles to show. It
must reflect the same tier the paid-feature guard enforces.
"""

from __future__ import annotations

import pytest

from tests.conftest import customer_auth_headers, store_auth_headers

pytestmark = pytest.mark.asyncio


async def test_entitlements_requires_a_store_session(app_client, customer_factory):
    user, customer = await customer_factory()
    response = await app_client.get(
        "/api/v1/stores/me/entitlements",
        headers=customer_auth_headers(user, customer),
    )
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "STORE_CONTEXT_REQUIRED"


async def test_free_store_entitlements(app_client, store_factory):
    user, store, membership = await store_factory()
    response = await app_client.get(
        "/api/v1/stores/me/entitlements",
        headers=store_auth_headers(user, store, membership),
    )
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["tier"] == "FREE"
    assert set(data["features"]) == {
        "products",
        "discounts",
        "locations",
        "subscription",
        "store_profile",
    }
    assert "campaigns" not in data["features"]


async def test_paid_store_entitlements(
    app_client, store_factory, paid_subscription_factory
):
    user, store, membership = await store_factory()
    await paid_subscription_factory(store.id)
    response = await app_client.get(
        "/api/v1/stores/me/entitlements",
        headers=store_auth_headers(user, store, membership),
    )
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["tier"] == "PAID"
    assert "campaigns" in data["features"]
    assert "pos_orders" in data["features"]
