"""Campaign routes over the real HTTP layer + real Postgres.

Focus: the envelope shape, auth gating, the `campaign:manage` tier (OWNER +
MANAGER, not EMPLOYEE), the create workflow returning generated creative, and
`meta_api_key` never appearing in a response.

The ad-generation provider is monkeypatched to a scripted mock so the suite
makes no network call regardless of the ambient `LLM_PROVIDER`.
"""

from __future__ import annotations

import uuid

import pytest

from app.ai.providers.base import LLMResponse
from app.ai.providers.mock import MockLLMProvider
from app.core.enums import Role
from tests.conftest import customer_auth_headers, store_auth_headers

pytestmark = pytest.mark.asyncio

_SCRIPTED = LLMResponse(
    content=(
        '{"headline": "HTTP headline", "primary_text": "HTTP body.", '
        '"description": "HTTP desc.", "call_to_action": "Shop now", '
        '"targeting_summary": "Everyone.", "hashtags": ["x"]}'
    )
)


@pytest.fixture(autouse=True)
def _scripted_ad_provider(monkeypatch):
    """Every CampaignService the routes build gets a scripted mock provider."""
    monkeypatch.setattr(
        "app.services.campaign_service._default_ad_provider",
        lambda: MockLLMProvider(script=[_SCRIPTED] * 10),
    )


async def _make_product(app_client, headers, name="Widget", price=100) -> str:
    created = await app_client.post(
        "/api/v1/products",
        headers=headers,
        json={"name": name, "price": price, "currency": "EGP"},
    )
    assert created.status_code == 201, created.text
    return created.json()["data"]["id"]


async def test_list_campaigns_without_token_is_401(app_client):
    response = await app_client.get("/api/v1/campaigns")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "MISSING_CREDENTIALS"


async def test_customer_token_on_campaign_route_is_403(app_client, customer_factory):
    user, customer = await customer_factory()
    response = await app_client.get(
        "/api/v1/campaigns", headers=customer_auth_headers(user, customer)
    )
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "STORE_CONTEXT_REQUIRED"


async def test_employee_is_denied_by_role_before_tier(
    app_client, store_factory, paid_subscription_factory
):
    # Even on a paid plan, an employee lacks campaign:manage — the role check
    # comes first, so the error is PERMISSION_DENIED, not SUBSCRIPTION_REQUIRED.
    user, store, membership = await store_factory(role=Role.STORE_EMPLOYEE)
    await paid_subscription_factory(store.id)
    response = await app_client.get(
        "/api/v1/campaigns", headers=store_auth_headers(user, store, membership)
    )
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "PERMISSION_DENIED"


async def test_free_tier_store_cannot_use_campaigns(app_client, store_factory):
    # An owner (has the role) but no live subscription — blocked on the tier.
    user, store, membership = await store_factory(role=Role.STORE_OWNER)
    response = await app_client.get(
        "/api/v1/campaigns", headers=store_auth_headers(user, store, membership)
    )
    assert response.status_code == 403
    body = response.json()["error"]
    assert body["code"] == "SUBSCRIPTION_REQUIRED"
    assert body["details"]["feature"] == "campaigns"


async def test_manager_can_create_a_campaign(
    app_client, store_factory, paid_subscription_factory
):
    user, store, membership = await store_factory(role=Role.STORE_MANAGER)
    await paid_subscription_factory(store.id)
    headers = store_auth_headers(user, store, membership)
    product_id = await _make_product(app_client, headers)

    created = await app_client.post(
        "/api/v1/campaigns",
        headers=headers,
        json={
            "product_ids": [product_id],
            "daily_budget": 300,
            "currency": "EGP",
            "target_audience": "Women 25-40 in Cairo",
            "duration_days": 10,
            "facebook_page": "mystore",
            "meta_api_key": "SECRET-KEY-XYZ",
        },
    )
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["success"] is True
    data = body["data"]
    assert data["status"] == "DRAFT"
    assert data["ad_creative"]["headline"] == "HTTP headline"
    assert data["has_meta_key"] is True
    # the secret must never be serialised
    assert "meta_api_key" not in created.text


async def test_create_rejects_a_foreign_product(
    app_client, store_factory, paid_subscription_factory
):
    owner_a, store_a, mem_a = await store_factory()
    await paid_subscription_factory(store_a.id)
    headers_a = store_auth_headers(owner_a, store_a, mem_a)

    # a product that belongs to store B
    owner_b, store_b, mem_b = await store_factory()
    headers_b = store_auth_headers(owner_b, store_b, mem_b)
    foreign_id = await _make_product(app_client, headers_b, name="Not yours")

    response = await app_client.post(
        "/api/v1/campaigns",
        headers=headers_a,
        json={
            "product_ids": [foreign_id],
            "daily_budget": 100,
            "target_audience": "anyone",
            "duration_days": 3,
        },
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "CAMPAIGN_PRODUCT_INVALID"


async def test_campaign_crud_and_status_round_trip(
    app_client, store_factory, paid_subscription_factory
):
    user, store, membership = await store_factory()
    await paid_subscription_factory(store.id)
    headers = store_auth_headers(user, store, membership)
    p1 = await _make_product(app_client, headers, name="A")
    p2 = await _make_product(app_client, headers, name="B")

    created = await app_client.post(
        "/api/v1/campaigns",
        headers=headers,
        json={
            "product_ids": [p1],
            "daily_budget": 150,
            "target_audience": "anyone",
            "duration_days": 5,
        },
    )
    cid = created.json()["data"]["id"]

    patched = await app_client.patch(
        f"/api/v1/campaigns/{cid}",
        headers=headers,
        json={"product_ids": [p1, p2], "daily_budget": 400},
    )
    assert patched.status_code == 200
    assert len(patched.json()["data"]["products"]) == 2
    assert patched.json()["data"]["daily_budget"] == "400.00"

    launched = await app_client.patch(
        f"/api/v1/campaigns/{cid}/status",
        headers=headers,
        json={"status": "RUNNING"},
    )
    assert launched.status_code == 200
    assert launched.json()["data"]["status"] == "RUNNING"
    assert launched.json()["data"]["starts_at"] is not None

    listed = await app_client.get("/api/v1/campaigns", headers=headers)
    assert listed.json()["data"]["total"] == 1


async def test_unknown_campaign_is_404(
    app_client, store_factory, paid_subscription_factory
):
    user, store, membership = await store_factory()
    await paid_subscription_factory(store.id)
    response = await app_client.get(
        f"/api/v1/campaigns/{uuid.uuid4()}",
        headers=store_auth_headers(user, store, membership),
    )
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "CAMPAIGN_NOT_FOUND"
