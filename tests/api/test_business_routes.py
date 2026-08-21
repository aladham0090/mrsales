"""Phase 6: product/store/discount/location/delivery/customer/pricing routes
over the real HTTP layer + real Postgres.

Focus: the envelope shape (Section 20), auth gating (401/403), tenant
isolation reaching all the way to HTTP, and route-ordering traps (a literal
path segment like `/search` must not be swallowed by a `/{id}` route).
"""

from __future__ import annotations

from decimal import Decimal

import pytest

from app.core.enums import Role
from tests.conftest import customer_auth_headers, store_auth_headers

pytestmark = pytest.mark.asyncio


# --- envelope & auth gating ---------------------------------------------


async def test_list_products_without_token_is_401(app_client):
    response = await app_client.get("/api/v1/products")
    assert response.status_code == 401
    body = response.json()
    assert body["success"] is False
    assert body["error"]["code"] == "MISSING_CREDENTIALS"


async def test_customer_token_on_store_route_is_403(
    app_client, customer_factory
):
    user, customer = await customer_factory()
    headers = customer_auth_headers(user, customer)
    response = await app_client.get("/api/v1/products", headers=headers)
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "STORE_CONTEXT_REQUIRED"


async def test_employee_cannot_write_a_discount(app_client, store_factory):
    user, store, membership = await store_factory(role=Role.STORE_EMPLOYEE)
    headers = store_auth_headers(user, store, membership)
    response = await app_client.post(
        "/api/v1/discounts",
        headers=headers,
        json={
            "name": "Employee discount",
            "discount_type": "PERCENTAGE",
            "discount_value": "5.00",
        },
    )
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "PERMISSION_DENIED"


# --- route ordering: literal segments must beat {id} matching -----------


async def test_products_search_route_is_not_swallowed_by_id_route(
    app_client, store_factory, product_factory
):
    _, store, _ = await store_factory()
    await product_factory(store.id, name="Findable Widget")

    response = await app_client.get(
        "/api/v1/products/search", params={"query": "Findable"}
    )
    assert response.status_code == 200
    body = response.json()
    assert body["success"] is True
    assert any(p["name"] == "Findable Widget" for p in body["data"])


async def test_discounts_public_route_is_not_swallowed_by_id_route(
    app_client, store_factory
):
    _, store, _ = await store_factory()
    response = await app_client.get(
        "/api/v1/discounts/public", params={"store_id": str(store.id)}
    )
    assert response.status_code == 200
    assert response.json()["data"] == []


# --- product CRUD happy path over HTTP -----------------------------------


async def test_product_crud_round_trip_over_http(app_client, store_factory):
    user, store, membership = await store_factory()
    headers = store_auth_headers(user, store, membership)

    created = await app_client.post(
        "/api/v1/products",
        headers=headers,
        json={"name": "Blue Mug", "price": "25.00", "sku": "MUG-1"},
    )
    assert created.status_code == 201
    product = created.json()["data"]
    assert product["store_id"] == str(store.id)

    fetched = await app_client.get(
        f"/api/v1/products/{product['id']}", headers=headers
    )
    assert fetched.status_code == 200
    assert fetched.json()["data"]["name"] == "Blue Mug"

    updated = await app_client.patch(
        f"/api/v1/products/{product['id']}",
        headers=headers,
        json={"price": "30.00"},
    )
    assert updated.status_code == 200
    assert updated.json()["data"]["price"] == "30.00"

    deleted = await app_client.delete(
        f"/api/v1/products/{product['id']}", headers=headers
    )
    assert deleted.status_code == 200

    after_delete = await app_client.get(
        f"/api/v1/products/{product['id']}", headers=headers
    )
    assert after_delete.status_code == 404
    assert after_delete.json()["error"]["code"] == "PRODUCT_NOT_FOUND"


async def test_product_from_another_store_is_404_not_403(
    app_client, store_factory, product_factory
):
    user, store_a, membership = await store_factory()
    _, store_b, _ = await store_factory()
    foreign_product = await product_factory(store_b.id)
    headers = store_auth_headers(user, store_a, membership)

    response = await app_client.get(
        f"/api/v1/products/{foreign_product.id}", headers=headers
    )
    assert response.status_code == 404


# --- pricing quote over HTTP -----------------------------------------------


async def test_pricing_quote_endpoint_computes_server_side(
    app_client, store_factory, product_factory
):
    _, store, _ = await store_factory()
    product = await product_factory(store.id, price=Decimal("40.00"))

    response = await app_client.post(
        "/api/v1/pricing/quote",
        json={
            "store_id": str(store.id),
            "items": [{"product_id": str(product.id), "quantity": 2}],
        },
    )
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["subtotal"] == "80.00"
    assert data["total"] == "80.00"


async def test_pricing_quote_ignores_any_client_supplied_amount_field(
    app_client, store_factory, product_factory
):
    """The schema is `extra='forbid'` for CartLineInput; a client-supplied price
    field must be rejected outright, not silently accepted or ignored."""
    _, store, _ = await store_factory()
    product = await product_factory(store.id, price=Decimal("40.00"))

    response = await app_client.post(
        "/api/v1/pricing/quote",
        json={
            "store_id": str(store.id),
            "items": [
                {"product_id": str(product.id), "quantity": 1, "price": "0.01"}
            ],
        },
    )
    assert response.status_code == 422


# --- store deactivation blocks writes over HTTP ----------------------------


async def test_deactivated_store_rejects_product_write_over_http(
    app_client, store_factory
):
    user, store, membership = await store_factory()
    headers = store_auth_headers(user, store, membership)

    deactivate = await app_client.post(
        "/api/v1/stores/me/deactivate", headers=headers, json={}
    )
    assert deactivate.status_code == 200

    response = await app_client.post(
        "/api/v1/products",
        headers=headers,
        json={"name": "Too late", "price": "10.00"},
    )
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "STORE_INACTIVE"


# --- customer profile scoping ----------------------------------------------


async def test_customer_me_route_never_takes_a_customer_id_parameter(
    app_client, customer_factory
):
    user, customer = await customer_factory()
    headers = customer_auth_headers(user, customer)

    response = await app_client.get("/api/v1/customers/me", headers=headers)
    assert response.status_code == 200
    assert response.json()["data"]["id"] == str(customer.id)


async def test_store_token_on_customer_route_is_403(app_client, store_factory):
    user, store, membership = await store_factory()
    headers = store_auth_headers(user, store, membership)

    response = await app_client.get("/api/v1/customers/me", headers=headers)
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "CUSTOMER_CONTEXT_REQUIRED"
