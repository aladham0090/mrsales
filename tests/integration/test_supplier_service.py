"""SupplierService against the real database.

Focus: tenant scoping (a supplier is invisible outside its store), the
product/supplier link table's single-primary rule, and soft deactivation.
"""

from __future__ import annotations

import uuid
from decimal import Decimal

import pytest

from app.core.exceptions import ProductNotFoundException, SupplierNotFoundException
from app.repositories.supplier_repository import ProductSupplierRepository
from app.schemas.supplier import (
    ProductSupplierLinkRequest,
    SupplierCreateRequest,
    SupplierUpdateRequest,
)
from app.services.supplier_service import SupplierService
from tests.conftest import make_store_auth

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


async def test_create_supplier_scopes_to_the_token_store(db_session, store_factory):
    user, store, membership = await store_factory()
    auth = make_store_auth(user, store, membership)
    service = SupplierService(db_session)

    supplier = await service.create(
        auth,
        SupplierCreateRequest(name="Acme Wholesale", payment_terms_days=30),
    )

    assert supplier.store_id == store.id
    assert supplier.is_active is True
    assert supplier.payment_terms_days == 30


async def test_supplier_of_another_store_is_not_found(db_session, store_factory):
    user_a, store_a, membership_a = await store_factory()
    user_b, store_b, membership_b = await store_factory()
    service = SupplierService(db_session)

    supplier = await service.create(
        make_store_auth(user_a, store_a, membership_a),
        SupplierCreateRequest(name="Store A supplier"),
    )

    with pytest.raises(SupplierNotFoundException):
        await service.get(make_store_auth(user_b, store_b, membership_b), supplier.id)


async def test_update_supplier_applies_only_provided_fields(db_session, store_factory):
    user, store, membership = await store_factory()
    auth = make_store_auth(user, store, membership)
    service = SupplierService(db_session)
    supplier = await service.create(
        auth, SupplierCreateRequest(name="Original", contact_person="Ann")
    )

    updated = await service.update(
        auth, supplier.id, SupplierUpdateRequest(name="Renamed")
    )

    assert updated.name == "Renamed"
    assert updated.contact_person == "Ann"


async def test_deactivate_is_soft(db_session, store_factory):
    user, store, membership = await store_factory()
    auth = make_store_auth(user, store, membership)
    service = SupplierService(db_session)
    supplier = await service.create(auth, SupplierCreateRequest(name="Gone"))

    await service.deactivate(auth, supplier.id)

    still_there = await service.get(auth, supplier.id)
    assert still_there.is_active is False


async def test_list_filters_inactive_and_counts(db_session, store_factory):
    user, store, membership = await store_factory()
    auth = make_store_auth(user, store, membership)
    service = SupplierService(db_session)
    keep = await service.create(auth, SupplierCreateRequest(name="Keep"))
    drop = await service.create(auth, SupplierCreateRequest(name="Drop"))
    await service.deactivate(auth, drop.id)

    rows, total = await service.list_for_store(auth, include_inactive=False)

    assert [row.id for row in rows] == [keep.id]
    assert total == 1


async def test_link_product_creates_then_updates_the_pairing(
    db_session, store_factory, product_factory
):
    user, store, membership = await store_factory()
    auth = make_store_auth(user, store, membership)
    service = SupplierService(db_session)
    supplier = await service.create(auth, SupplierCreateRequest(name="Acme"))
    product = await product_factory(store.id)

    first = await service.link_product(
        auth,
        supplier.id,
        ProductSupplierLinkRequest(
            product_id=product.id, cost_price=Decimal("40.00"), is_primary=True
        ),
    )
    second = await service.link_product(
        auth,
        supplier.id,
        ProductSupplierLinkRequest(
            product_id=product.id, cost_price=Decimal("45.50"), is_primary=True
        ),
    )

    # Same row updated, never a duplicate pairing (UNIQUE product_id+supplier_id).
    assert first.id == second.id
    assert second.cost_price == Decimal("45.50")


async def test_only_one_primary_supplier_survives_per_product(
    db_session, store_factory, product_factory
):
    user, store, membership = await store_factory()
    auth = make_store_auth(user, store, membership)
    service = SupplierService(db_session)
    product = await product_factory(store.id)
    first = await service.create(auth, SupplierCreateRequest(name="First"))
    second = await service.create(auth, SupplierCreateRequest(name="Second"))

    await service.link_product(
        auth,
        first.id,
        ProductSupplierLinkRequest(
            product_id=product.id, cost_price=Decimal("10.00"), is_primary=True
        ),
    )
    await service.link_product(
        auth,
        second.id,
        ProductSupplierLinkRequest(
            product_id=product.id, cost_price=Decimal("12.00"), is_primary=True
        ),
    )

    links = await ProductSupplierRepository(db_session).list_for_product(
        product.id, store.id
    )
    primaries = [link.supplier_id for link in links if link.is_primary]
    assert primaries == [second.id]


async def test_cannot_link_another_stores_product(
    db_session, store_factory, product_factory
):
    user_a, store_a, membership_a = await store_factory()
    _, store_b, _ = await store_factory()
    auth = make_store_auth(user_a, store_a, membership_a)
    service = SupplierService(db_session)
    supplier = await service.create(auth, SupplierCreateRequest(name="Acme"))
    foreign_product = await product_factory(store_b.id)

    with pytest.raises(ProductNotFoundException):
        await service.link_product(
            auth,
            supplier.id,
            ProductSupplierLinkRequest(
                product_id=foreign_product.id, cost_price=Decimal("10.00")
            ),
        )


async def test_unlink_removes_the_pairing(db_session, store_factory, product_factory):
    user, store, membership = await store_factory()
    auth = make_store_auth(user, store, membership)
    service = SupplierService(db_session)
    supplier = await service.create(auth, SupplierCreateRequest(name="Acme"))
    product = await product_factory(store.id)
    await service.link_product(
        auth,
        supplier.id,
        ProductSupplierLinkRequest(product_id=product.id, cost_price=Decimal("10.00")),
    )

    await service.unlink_product(auth, supplier.id, product.id)

    assert await service.list_supplier_products(auth, supplier.id) == []


async def test_unlink_unknown_pairing_raises(db_session, store_factory):
    user, store, membership = await store_factory()
    auth = make_store_auth(user, store, membership)
    service = SupplierService(db_session)
    supplier = await service.create(auth, SupplierCreateRequest(name="Acme"))

    with pytest.raises(SupplierNotFoundException):
        await service.unlink_product(auth, supplier.id, uuid.uuid4())
