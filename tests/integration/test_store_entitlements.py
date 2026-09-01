"""Store subscription tier + feature entitlements (V1.0.0.4).

"Free" is defined by the absence of a live subscription, with no `tier`
column on the plan. A free store sees only Products / Discounts / Locations /
Subscription / Store profile; a store with any ACTIVE or TRIALING in-window
subscription sees everything.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from app.core.entitlements import FREE_TIER_FEATURES, StoreFeature, tier_allows
from app.core.enums import StoreTier, SubscriptionStatus
from app.models.subscription import Subscription, SubscriptionPlan
from app.services.subscription_service import SubscriptionService
from tests.conftest import make_store_auth

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


async def _add_subscription(
    db_session,
    store_id,
    *,
    status: SubscriptionStatus,
    start_offset_days: int = -1,
    end_offset_days: int | None = 29,
) -> Subscription:
    plan = SubscriptionPlan(
        code=f"p-{store_id.hex[:8]}",
        name="Plan",
        price=Decimal("499.00"),
        billing_period_days=30,
        is_active=True,
    )
    db_session.add(plan)
    await db_session.flush()
    now = datetime.now(timezone.utc)
    sub = Subscription(
        store_id=store_id,
        plan_id=plan.id,
        status=status,
        start_at=now + timedelta(days=start_offset_days),
        end_at=None
        if end_offset_days is None
        else now + timedelta(days=end_offset_days),
        renewal_at=now + timedelta(days=29),
    )
    db_session.add(sub)
    await db_session.commit()
    return sub


async def test_store_with_no_subscription_is_free(db_session, store_factory):
    user, store, membership = await store_factory()
    auth = make_store_auth(user, store, membership)

    tier = await SubscriptionService(db_session).get_effective_tier(auth)

    assert tier is StoreTier.FREE


@pytest.mark.parametrize(
    "status", [SubscriptionStatus.ACTIVE, SubscriptionStatus.TRIALING]
)
async def test_live_subscription_makes_the_store_paid(
    db_session, store_factory, status
):
    user, store, membership = await store_factory()
    await _add_subscription(db_session, store.id, status=status)
    auth = make_store_auth(user, store, membership)

    tier = await SubscriptionService(db_session).get_effective_tier(auth)

    assert tier is StoreTier.PAID


@pytest.mark.parametrize(
    "status",
    [
        SubscriptionStatus.CANCELLED,
        SubscriptionStatus.EXPIRED,
        SubscriptionStatus.PAST_DUE,
    ],
)
async def test_non_live_subscription_leaves_the_store_free(
    db_session, store_factory, status
):
    user, store, membership = await store_factory()
    await _add_subscription(db_session, store.id, status=status)
    auth = make_store_auth(user, store, membership)

    tier = await SubscriptionService(db_session).get_effective_tier(auth)

    assert tier is StoreTier.FREE


async def test_expired_window_leaves_the_store_free(db_session, store_factory):
    user, store, membership = await store_factory()
    # ACTIVE status but the window has already closed
    await _add_subscription(
        db_session,
        store.id,
        status=SubscriptionStatus.ACTIVE,
        start_offset_days=-40,
        end_offset_days=-1,
    )
    auth = make_store_auth(user, store, membership)

    tier = await SubscriptionService(db_session).get_effective_tier(auth)

    assert tier is StoreTier.FREE


async def test_entitlements_feature_sets(db_session, store_factory):
    user, store, membership = await store_factory()
    auth = make_store_auth(user, store, membership)
    svc = SubscriptionService(db_session)

    tier, features = await svc.get_entitlements(auth)
    assert tier is StoreTier.FREE
    assert features == FREE_TIER_FEATURES
    assert StoreFeature.CAMPAIGNS not in features
    assert StoreFeature.STORE_PROFILE in features
    assert StoreFeature.PRODUCTS in features

    await _add_subscription(
        db_session, store.id, status=SubscriptionStatus.ACTIVE
    )
    tier, features = await svc.get_entitlements(auth)
    assert tier is StoreTier.PAID
    assert StoreFeature.CAMPAIGNS in features
    assert StoreFeature.POS_ORDERS in features
    assert all(tier_allows(StoreTier.PAID, f) for f in StoreFeature)
