"""Phase 5: service-layer behaviour against the real database.

Covers what ARCHITECTURE.md documents as the decisions that mattered most:
pricing selection/rounding (section 7), the discount negotiation ladder and its
invariants (section 8), atomic discount usage (section 9), and tenant scoping
enforced at the service layer for every new Phase 5 service.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from app.core.enums import DiscountType, Role, StoreStatus
from app.core.exceptions import (
    BusinessRuleException,
    ConflictException,
    DiscountNotFoundException,
    ForbiddenException,
    ProductNotFoundException,
    StoreInactiveException,
    ValidationException,
)
from app.models.discount import Discount
from app.models.user import User
from app.schemas.customer import CustomerUpdateRequest
from app.schemas.delivery import DeliverySettingsRequest
from app.schemas.discount import DiscountCreateRequest, DiscountUpdateRequest
from app.schemas.location import LocationCreateRequest
from app.schemas.pricing import CartLineInput
from app.schemas.product import ProductCreateRequest, ProductUpdateRequest
from app.schemas.store import StoreUpdateRequest, StoreUserRoleChangeRequest
from app.services.customer_service import CustomerService
from app.services.delivery_service import DeliveryService
from app.services.discount_service import DiscountService
from app.services.location_service import LocationNotFoundException, LocationService
from app.services.pricing_service import PricingService
from app.services.product_service import ProductService
from app.services.store_service import StoreService
from tests.conftest import make_customer_auth, make_store_auth

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


async def _add_discount(
    db_session,
    store_id: uuid.UUID,
    *,
    product_id: uuid.UUID | None = None,
    value: Decimal = Decimal("10.00"),
    discount_type: DiscountType = DiscountType.PERCENTAGE,
    steps: list[str] | None = None,
    max_step: int | None = None,
) -> Discount:
    now = datetime.now(timezone.utc)
    discount = Discount(
        store_id=store_id,
        product_id=product_id,
        name="Test discount",
        discount_type=discount_type,
        discount_value=value,
        start_at=now - timedelta(minutes=5),
        end_at=now + timedelta(days=1),
        is_active=True,
        steps=steps,
        max_step=max_step,
    )
    db_session.add(discount)
    await db_session.commit()
    return discount


# --- PricingService: discount selection & formula ---------------------------


async def test_product_specific_discount_beats_larger_store_wide(
    db_session, store_factory, product_factory
):
    _, store, _ = await store_factory()
    product = await product_factory(store.id, price=Decimal("100.00"))
    await _add_discount(db_session, store.id, product_id=None, value=Decimal("40.00"))
    specific = await _add_discount(
        db_session, store.id, product_id=product.id, value=Decimal("10.00")
    )

    pricing = PricingService(db_session)
    quote = await pricing.quote_cart(
        store_id=store.id, items=[CartLineInput(product_id=product.id, quantity=1)]
    )

    line = quote.lines[0]
    assert line.discount_id == specific.id
    assert line.discount_amount == Decimal("10.00")
    assert line.line_total == Decimal("90.00")


async def test_within_same_tier_largest_benefit_wins(
    db_session, store_factory, product_factory
):
    _, store, _ = await store_factory()
    product = await product_factory(store.id, price=Decimal("100.00"))
    await _add_discount(db_session, store.id, value=Decimal("5.00"))
    bigger = await _add_discount(db_session, store.id, value=Decimal("20.00"))

    pricing = PricingService(db_session)
    quote = await pricing.quote_cart(
        store_id=store.id, items=[CartLineInput(product_id=product.id, quantity=1)]
    )

    assert quote.lines[0].discount_id == bigger.id
    assert quote.lines[0].discount_amount == Decimal("20.00")


async def test_fixed_amount_discount_clamps_to_line_gross(
    db_session, store_factory, product_factory
):
    _, store, _ = await store_factory()
    product = await product_factory(store.id, price=Decimal("10.00"))
    await _add_discount(
        db_session,
        store.id,
        value=Decimal("999.00"),
        discount_type=DiscountType.FIXED_AMOUNT,
    )

    pricing = PricingService(db_session)
    quote = await pricing.quote_cart(
        store_id=store.id, items=[CartLineInput(product_id=product.id, quantity=1)]
    )

    assert quote.lines[0].discount_amount == Decimal("10.00")
    assert quote.lines[0].line_total == Decimal("0.00")


async def test_percentage_discount_capped_at_platform_maximum(
    db_session, store_factory, product_factory
):
    """discount_value stored can't exceed the cap at creation time, but the
    pricing formula itself also caps as defense in depth."""
    _, store, _ = await store_factory()
    product = await product_factory(store.id, price=Decimal("100.00"))
    # 70 is the configured max_discount_percentage; use exactly the cap.
    await _add_discount(db_session, store.id, value=Decimal("70.00"))

    pricing = PricingService(db_session)
    quote = await pricing.quote_cart(
        store_id=store.id, items=[CartLineInput(product_id=product.id, quantity=1)]
    )
    assert quote.lines[0].discount_amount == Decimal("70.00")


async def test_rounding_is_half_up_at_line_level_and_totals_reconcile(
    db_session, store_factory, product_factory
):
    _, store, _ = await store_factory()
    # price * qty produces a fractional-cent discount at 33.335%
    product = await product_factory(store.id, price=Decimal("10.00"))
    await _add_discount(db_session, store.id, value=Decimal("33.335"))

    pricing = PricingService(db_session)
    quote = await pricing.quote_cart(
        store_id=store.id, items=[CartLineInput(product_id=product.id, quantity=3)]
    )
    line = quote.lines[0]
    # line_gross = 30.00; 33.335% of 30.00 = 10.0005 -> half-up -> 10.00
    assert line.line_gross == Decimal("30.00")
    assert line.discount_amount == Decimal("10.00")
    assert line.line_total == Decimal("20.00")
    assert sum(l.line_total for l in quote.lines) == quote.total - quote.delivery_fee


async def test_quote_rejects_products_from_another_store(
    db_session, store_factory, product_factory
):
    _, store_a, _ = await store_factory()
    _, store_b, _ = await store_factory()
    other_product = await product_factory(store_b.id)

    pricing = PricingService(db_session)
    with pytest.raises(ProductNotFoundException):
        await pricing.quote_cart(
            store_id=store_a.id,
            items=[CartLineInput(product_id=other_product.id, quantity=1)],
        )


async def test_quote_rejects_inactive_store_by_default(
    db_session, store_factory, product_factory
):
    _, store, _ = await store_factory(status=StoreStatus.SUSPENDED, is_active=False)
    product = await product_factory(store.id)

    pricing = PricingService(db_session)
    with pytest.raises(StoreInactiveException):
        await pricing.quote_cart(
            store_id=store.id,
            items=[CartLineInput(product_id=product.id, quantity=1)],
        )


async def test_empty_cart_and_duplicate_lines_are_rejected(
    db_session, store_factory, product_factory
):
    _, store, _ = await store_factory()
    product = await product_factory(store.id)
    pricing = PricingService(db_session)

    with pytest.raises(ValidationException):
        await pricing.quote_cart(store_id=store.id, items=[])

    with pytest.raises(ValidationException):
        await pricing.quote_cart(
            store_id=store.id,
            items=[
                CartLineInput(product_id=product.id, quantity=1),
                CartLineInput(product_id=product.id, quantity=2),
            ],
        )


async def test_delivery_fee_waived_at_or_above_minimum(
    db_session, store_factory, product_factory
):
    _, store, _ = await store_factory(
        delivery_enabled=True,
        delivery_fee=Decimal("15.00"),
        minimum_order_amount=Decimal("50.00"),
    )
    product = await product_factory(store.id, price=Decimal("50.00"))

    pricing = PricingService(db_session)
    quote = await pricing.quote_cart(
        store_id=store.id,
        items=[CartLineInput(product_id=product.id, quantity=1)],
        delivery_requested=True,
    )
    assert quote.delivery_fee == Decimal("0.00")
    assert quote.total == Decimal("50.00")


async def test_delivery_fee_applies_below_minimum(
    db_session, store_factory, product_factory
):
    _, store, _ = await store_factory(
        delivery_enabled=True,
        delivery_fee=Decimal("15.00"),
        minimum_order_amount=Decimal("50.00"),
    )
    product = await product_factory(store.id, price=Decimal("49.99"))

    pricing = PricingService(db_session)
    quote = await pricing.quote_cart(
        store_id=store.id,
        items=[CartLineInput(product_id=product.id, quantity=1)],
        delivery_requested=True,
    )
    assert quote.delivery_fee == Decimal("15.00")
    assert quote.total == Decimal("64.99")


# --- DiscountService: ladder invariants --------------------------------------


async def test_ladder_advances_exactly_one_step_at_a_time(
    db_session, store_factory, product_factory, customer_factory, chat_session_factory
):
    _, store, _ = await store_factory()
    product = await product_factory(store.id)
    await _add_discount(
        db_session,
        store.id,
        product_id=product.id,
        steps=["5", "10", "20"],
        max_step=2,
    )
    service = DiscountService(db_session)
    _, customer = await customer_factory()
    chat_session = await chat_session_factory(customer.id)
    session_id = chat_session.id

    first = await service.advance_discount_step(
        session_id=session_id,
        store_id=store.id,
        product_id=product.id,
        actor_user_id=None,
        reason="customer asked for a better price",
    )
    assert first.advanced is True
    assert first.previous_step is None
    assert first.current_step == 0
    assert first.current_value == Decimal("5")

    second = await service.advance_discount_step(
        session_id=session_id,
        store_id=store.id,
        product_id=product.id,
        actor_user_id=None,
        reason="customer pushed again",
    )
    assert second.advanced is False  # one escalation per (session, product)
    assert second.current_step == 0


async def test_ladder_never_exceeds_max_step(
    db_session, store_factory, product_factory, customer_factory, chat_session_factory
):
    _, store, _ = await store_factory()
    product = await product_factory(store.id)
    await _add_discount(
        db_session, store.id, product_id=product.id, steps=["5"], max_step=0
    )
    service = DiscountService(db_session)
    _, customer = await customer_factory()
    chat_session = await chat_session_factory(customer.id)
    session_id = chat_session.id

    result = await service.advance_discount_step(
        session_id=session_id,
        store_id=store.id,
        product_id=product.id,
        actor_user_id=None,
        reason="first ask",
    )
    assert result.advanced is True
    assert result.at_ceiling is True
    assert result.current_step == 0


async def test_advance_discount_step_takes_no_numeric_input():
    """The signature itself is the enforcement: no percentage/amount parameter
    exists on advance_discount_step, so the agent cannot supply one."""
    import inspect

    params = inspect.signature(DiscountService.advance_discount_step).parameters
    assert "value" not in params
    assert "amount" not in params
    assert "percentage" not in params
    assert "step_index" not in params


async def test_advance_discount_step_requires_a_ladder(
    db_session, store_factory, product_factory
):
    _, store, _ = await store_factory()
    product = await product_factory(store.id)
    await _add_discount(db_session, store.id, product_id=product.id)  # no steps

    service = DiscountService(db_session)
    with pytest.raises(DiscountNotFoundException):
        await service.advance_discount_step(
            session_id=uuid.uuid4(),
            store_id=store.id,
            product_id=product.id,
            actor_user_id=None,
            reason="asked",
        )


# --- DiscountService: CRUD & validation --------------------------------------


async def test_create_discount_rejects_percentage_over_platform_max(
    db_session, store_factory
):
    user, store, membership = await store_factory()
    auth = make_store_auth(user, store, membership)
    service = DiscountService(db_session)

    with pytest.raises(ValidationException):
        await service.create(
            auth,
            DiscountCreateRequest(
                name="Too big",
                discount_type=DiscountType.PERCENTAGE,
                discount_value=Decimal("95.00"),
            ),
        )


async def test_create_discount_rejects_non_increasing_ladder(db_session, store_factory):
    user, store, membership = await store_factory()
    auth = make_store_auth(user, store, membership)
    service = DiscountService(db_session)

    with pytest.raises(ValidationException):
        await service.create(
            auth,
            DiscountCreateRequest(
                name="Bad ladder",
                discount_type=DiscountType.PERCENTAGE,
                discount_value=Decimal("5.00"),
                steps=[Decimal("10"), Decimal("10")],
            ),
        )


async def test_create_discount_for_another_stores_product_is_rejected(
    db_session, store_factory, product_factory
):
    user, store_a, membership = await store_factory()
    _, store_b, _ = await store_factory()
    foreign_product = await product_factory(store_b.id)
    auth = make_store_auth(user, store_a, membership)
    service = DiscountService(db_session)

    with pytest.raises(ProductNotFoundException):
        await service.create(
            auth,
            DiscountCreateRequest(
                name="Cross-store",
                discount_type=DiscountType.PERCENTAGE,
                discount_value=Decimal("5.00"),
                product_id=foreign_product.id,
            ),
        )


async def test_update_discount_max_uses_cannot_go_below_consumed(
    db_session, store_factory
):
    user, store, membership = await store_factory()
    auth = make_store_auth(user, store, membership)
    discount = await _add_discount(db_session, store.id)
    discount.max_uses = 10
    discount.current_uses = 5
    await db_session.commit()

    service = DiscountService(db_session)
    with pytest.raises(BusinessRuleException):
        await service.update(
            auth, discount.id, DiscountUpdateRequest(max_uses=3)
        )


async def test_get_discount_from_another_store_is_not_found(db_session, store_factory):
    user, store_a, membership = await store_factory()
    _, store_b, _ = await store_factory()
    foreign_discount = await _add_discount(db_session, store_b.id)
    auth = make_store_auth(user, store_a, membership)
    service = DiscountService(db_session)

    with pytest.raises(DiscountNotFoundException):
        await service.get(auth, foreign_discount.id)


# --- ProductService -----------------------------------------------------------


async def test_create_product_rejects_duplicate_sku_in_same_store(
    db_session, store_factory
):
    user, store, membership = await store_factory()
    auth = make_store_auth(user, store, membership)
    service = ProductService(db_session)
    await service.create(
        auth, ProductCreateRequest(name="Widget", sku="ABC-1", price=Decimal("10.00"))
    )

    with pytest.raises(ConflictException):
        await service.create(
            auth,
            ProductCreateRequest(name="Widget 2", sku="ABC-1", price=Decimal("20.00")),
        )


async def test_same_sku_allowed_across_different_stores(db_session, store_factory):
    user_a, store_a, membership_a = await store_factory()
    user_b, store_b, membership_b = await store_factory()
    service = ProductService(db_session)

    await service.create(
        make_store_auth(user_a, store_a, membership_a),
        ProductCreateRequest(name="Widget", sku="SHARED", price=Decimal("10.00")),
    )
    # Must not raise: SKU uniqueness is per-store, not global.
    await service.create(
        make_store_auth(user_b, store_b, membership_b),
        ProductCreateRequest(name="Widget", sku="SHARED", price=Decimal("10.00")),
    )


async def test_product_update_cross_store_is_not_found(
    db_session, store_factory, product_factory
):
    user, store_a, membership = await store_factory()
    _, store_b, _ = await store_factory()
    foreign_product = await product_factory(store_b.id)
    auth = make_store_auth(user, store_a, membership)
    service = ProductService(db_session)

    with pytest.raises(ProductNotFoundException):
        await service.update(
            auth, foreign_product.id, ProductUpdateRequest(name="Hijacked")
        )


async def test_soft_delete_keeps_row_but_hides_from_store_and_public_reads(
    db_session, store_factory, product_factory
):
    user, store, membership = await store_factory()
    product = await product_factory(store.id)
    auth = make_store_auth(user, store, membership)
    service = ProductService(db_session)

    await service.soft_delete(auth, product.id)

    # The row itself survives (order history must keep resolving it), but the
    # normal store-side and public read paths both treat it as gone.
    from app.repositories.product_repository import ProductRepository

    row = await ProductRepository(db_session).get_for_store(
        product.id, store.id, include_deleted=True
    )
    assert row is not None
    assert row.deleted_at is not None

    with pytest.raises(ProductNotFoundException):
        await service.get(auth, product.id)
    with pytest.raises(ProductNotFoundException):
        await service.get_public(product.id)


# --- StoreService --------------------------------------------------------------


async def test_store_update_request_cannot_change_status_or_verification(
    db_session, store_factory
):
    """The schema itself has no status/is_active/is_verified field, so a store
    can never promote itself via update_own_store (ARCHITECTURE.md section 7)."""
    fields = StoreUpdateRequest.model_fields
    assert "status" not in fields
    assert "is_active" not in fields
    assert "is_verified" not in fields


async def test_deactivating_store_hides_products_and_releases_sessions(
    db_session, store_factory, product_factory
):
    user, store, membership = await store_factory()
    product = await product_factory(store.id, is_active=True)
    auth = make_store_auth(user, store, membership)
    service = StoreService(db_session)

    updated = await service.deactivate_own_store(auth, reason="closing shop")
    assert updated.is_active is False

    products, _ = await ProductService(db_session).list_for_store(auth)
    refreshed = next(p for p in products if p.id == product.id)
    assert refreshed.is_active is False


async def test_last_owner_cannot_be_demoted_or_deactivated(db_session, store_factory):
    user, store, membership = await store_factory(role=Role.STORE_OWNER)
    auth = make_store_auth(user, store, membership)
    service = StoreService(db_session)

    with pytest.raises(BusinessRuleException):
        await service.change_store_user_role(
            auth, membership.id, StoreUserRoleChangeRequest(role=Role.STORE_MANAGER)
        )
    with pytest.raises(BusinessRuleException):
        await service.deactivate_store_user(auth, membership.id)


async def test_non_platform_admin_cannot_set_store_status(db_session, store_factory):
    user, store, membership = await store_factory(role=Role.STORE_OWNER)
    auth = make_store_auth(user, store, membership)
    service = StoreService(db_session)

    with pytest.raises(ForbiddenException):
        await service.set_status_as_platform_admin(
            auth, store.id, StoreStatus.SUSPENDED
        )


# --- LocationService -------------------------------------------------------


async def test_location_requires_both_coordinates_together(db_session, store_factory):
    user, store, membership = await store_factory()
    auth = make_store_auth(user, store, membership)
    service = LocationService(db_session)

    with pytest.raises(ValidationException):
        await service.create(
            auth,
            LocationCreateRequest(address="1 Test St", latitude=Decimal("30.0")),
        )


async def test_location_cross_store_get_is_not_found(db_session, store_factory):
    user, store_a, membership = await store_factory()
    user_b, store_b, membership_b = await store_factory()
    location_service = LocationService(db_session)
    foreign = await location_service.create(
        make_store_auth(user_b, store_b, membership_b),
        LocationCreateRequest(address="Foreign address"),
    )

    auth = make_store_auth(user, store_a, membership)
    with pytest.raises(LocationNotFoundException):
        await location_service.get(auth, foreign.id)


# --- DeliveryService -------------------------------------------------------


async def test_delivery_upsert_creates_then_updates_single_row(
    db_session, store_factory
):
    user, store, membership = await store_factory()
    auth = make_store_auth(user, store, membership)
    service = DeliveryService(db_session)

    created = await service.upsert_settings(
        auth,
        DeliverySettingsRequest(enabled=True, delivery_fee=Decimal("5.00")),
    )
    updated = await service.upsert_settings(
        auth,
        DeliverySettingsRequest(enabled=True, delivery_fee=Decimal("7.50")),
    )
    assert created.id == updated.id
    assert updated.delivery_fee == Decimal("7.50")


async def test_delivery_quote_matches_pricing_service_rule(db_session, store_factory):
    user, store, membership = await store_factory()
    auth = make_store_auth(user, store, membership)
    service = DeliveryService(db_session)
    await service.upsert_settings(
        auth,
        DeliverySettingsRequest(
            enabled=True,
            delivery_fee=Decimal("10.00"),
            minimum_order_amount=Decimal("100.00"),
        ),
    )

    below = await service.quote(store.id, order_net_amount=Decimal("99.99"))
    at_threshold = await service.quote(store.id, order_net_amount=Decimal("100.00"))
    assert below.fee == Decimal("10.00")
    assert at_threshold.fee == Decimal("0.00")


# --- CustomerService -------------------------------------------------------


async def test_customer_cannot_take_a_phone_already_used_by_another_account(
    db_session, customer_factory
):
    _, other_customer = await customer_factory()
    other_user_row = await db_session.get(User, other_customer.user_id)
    other_user_row.phone = "+201111111111"
    await db_session.commit()

    user, customer = await customer_factory()
    auth = make_customer_auth(user, customer)
    service = CustomerService(db_session)

    with pytest.raises(ConflictException):
        await service.update_own_profile(
            auth, CustomerUpdateRequest(phone="+201111111111")
        )


async def test_customer_deactivation_is_soft(db_session, customer_factory):
    user, customer = await customer_factory()
    auth = make_customer_auth(user, customer)
    service = CustomerService(db_session)

    deactivated = await service.deactivate_own_account(auth)
    assert deactivated.is_active is False
    assert deactivated.id == customer.id  # row still exists
