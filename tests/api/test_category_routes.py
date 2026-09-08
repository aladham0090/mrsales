"""Category routes over the real HTTP layer + real Postgres (V1.0.0.7).

Focus: the envelope shape, auth gating, the `product:write` write tier, and
the product<->category link (filter + SET NULL on category delete).
"""

from __future__ import annotations

import uuid

import pytest

from app.core.enums import Role
from tests.conftest import customer_auth_headers, store_auth_headers

pytestmark = pytest.mark.asyncio


async def test_list_categories_without_token_is_401(app_client):
    response = await app_client.get("/api/v1/categories")
    assert response.status_code == 401


async def test_customer_token_on_category_route_is_403(app_client, customer_factory):
    user, customer = await customer_factory()
    response = await app_client.get(
        "/api/v1/categories", headers=customer_auth_headers(user, customer)
    )
    assert response.status_code == 403


async def test_category_crud_round_trip_over_http(app_client, store_factory):
    user, store, membership = await store_factory()
    headers = store_auth_headers(user, store, membership)

    created = await app_client.post(
        "/api/v1/categories", headers=headers, json={"name": "Drinks"}
    )
    assert created.status_code == 201
    body = created.json()
    assert body["success"] is True
    assert body["data"]["name"] == "Drinks"
    category_id = body["data"]["id"]

    listed = await app_client.get("/api/v1/categories", headers=headers)
    assert listed.status_code == 200
    assert listed.json()["data"]["total"] == 1

    patched = await app_client.patch(
        f"/api/v1/categories/{category_id}",
        headers=headers,
        json={"name": "Cold Drinks", "sort_order": 5},
    )
    assert patched.status_code == 200
    assert patched.json()["data"]["name"] == "Cold Drinks"
    assert patched.json()["data"]["sort_order"] == 5

    deleted = await app_client.delete(
        f"/api/v1/categories/{category_id}", headers=headers
    )
    assert deleted.status_code == 200

    # Soft-deleted: gone from the default list.
    listed_after = await app_client.get("/api/v1/categories", headers=headers)
    assert listed_after.json()["data"]["total"] == 0


async def test_duplicate_category_name_is_conflict(app_client, store_factory):
    user, store, membership = await store_factory()
    headers = store_auth_headers(user, store, membership)
    await app_client.post(
        "/api/v1/categories", headers=headers, json={"name": "Snacks"}
    )
    dup = await app_client.post(
        "/api/v1/categories", headers=headers, json={"name": "snacks"}
    )
    assert dup.status_code == 409
    assert dup.json()["error"]["code"] == "DUPLICATE_CATEGORY"


async def test_manager_can_create_a_category(app_client, store_factory):
    """`product:write` reaches MANAGER (unlike `store:manage` for suppliers)."""
    user, store, membership = await store_factory(role=Role.STORE_MANAGER)
    response = await app_client.post(
        "/api/v1/categories",
        headers=store_auth_headers(user, store, membership),
        json={"name": "Manager category"},
    )
    assert response.status_code == 201


async def test_unknown_category_is_404(app_client, store_factory):
    user, store, membership = await store_factory()
    response = await app_client.get(
        f"/api/v1/categories/{uuid.uuid4()}",
        headers=store_auth_headers(user, store, membership),
    )
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "CATEGORY_NOT_FOUND"


async def test_product_can_be_filed_under_a_category_and_filtered(
    app_client, store_factory
):
    user, store, membership = await store_factory()
    headers = store_auth_headers(user, store, membership)

    cat = await app_client.post(
        "/api/v1/categories", headers=headers, json={"name": "Bakery"}
    )
    category_id = cat.json()["data"]["id"]

    in_cat = await app_client.post(
        "/api/v1/products",
        headers=headers,
        json={"name": "Croissant", "price": "12.00", "category_id": category_id},
    )
    assert in_cat.status_code == 201
    assert in_cat.json()["data"]["category_id"] == category_id

    await app_client.post(
        "/api/v1/products",
        headers=headers,
        json={"name": "Loose nail", "price": "1.00"},
    )

    filtered = await app_client.get(
        f"/api/v1/products?category_id={category_id}", headers=headers
    )
    assert filtered.json()["data"]["total"] == 1
    assert filtered.json()["data"]["items"][0]["name"] == "Croissant"

    uncategorised = await app_client.get(
        "/api/v1/products?uncategorised=true", headers=headers
    )
    assert uncategorised.json()["data"]["total"] == 1
    assert uncategorised.json()["data"]["items"][0]["name"] == "Loose nail"


async def test_deleting_a_category_uncategorises_its_products(
    app_client, store_factory
):
    user, store, membership = await store_factory()
    headers = store_auth_headers(user, store, membership)

    cat = await app_client.post(
        "/api/v1/categories", headers=headers, json={"name": "Temp"}
    )
    category_id = cat.json()["data"]["id"]
    prod = await app_client.post(
        "/api/v1/products",
        headers=headers,
        json={"name": "Widget", "price": "5.00", "category_id": category_id},
    )
    product_id = prod.json()["data"]["id"]

    await app_client.delete(f"/api/v1/categories/{category_id}", headers=headers)

    fetched = await app_client.get(
        f"/api/v1/products/{product_id}", headers=headers
    )
    assert fetched.status_code == 200
    assert fetched.json()["data"]["category_id"] is None


async def test_product_create_with_foreign_category_is_404(
    app_client, store_factory
):
    user_a, store_a, mem_a = await store_factory()
    user_b, store_b, mem_b = await store_factory()

    cat_b = await app_client.post(
        "/api/v1/categories",
        headers=store_auth_headers(user_b, store_b, mem_b),
        json={"name": "Store B only"},
    )
    foreign_id = cat_b.json()["data"]["id"]

    response = await app_client.post(
        "/api/v1/products",
        headers=store_auth_headers(user_a, store_a, mem_a),
        json={"name": "X", "price": "1.00", "category_id": foreign_id},
    )
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "CATEGORY_NOT_FOUND"
