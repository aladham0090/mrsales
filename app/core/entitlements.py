"""Store feature entitlements by subscription tier (V1.0.0.4).

One source of truth for which store-drawer features a FREE-tier store may
use. The server is authoritative: `GET /stores/me/entitlements` returns this
list for the client to hide tiles cosmetically, and `require_paid_feature`
enforces it on the endpoints themselves so a hand-crafted request cannot
bypass the UI.

"Free" is defined by absence, not a plan column: a store with no live
(ACTIVE/TRIALING, in-window) subscription is FREE; any store with one is
PAID and sees everything.
"""

from __future__ import annotations

from enum import StrEnum

from app.core.enums import StoreTier


class StoreFeature(StrEnum):
    """Stable keys the Flutter drawer maps its tiles to."""

    PRODUCTS = "products"
    DISCOUNTS = "discounts"
    LOCATIONS = "locations"
    SUBSCRIPTION = "subscription"
    STORE_PROFILE = "store_profile"
    CAMPAIGNS = "campaigns"
    ASSISTANT = "assistant"
    INVENTORY = "inventory"
    SUPPLIERS = "suppliers"
    PURCHASE_ORDERS = "purchase_orders"
    STAFF = "staff"
    POS_ORDERS = "pos_orders"
    CONNECTORS = "connectors"
    HR = "hr"


# Visible on the FREE tier (owner decision, 2026-08-31). Store profile stays
# in so a store can always manage its own identity. Everything not listed
# here is PAID-only.
FREE_TIER_FEATURES: frozenset[StoreFeature] = frozenset(
    {
        StoreFeature.PRODUCTS,
        StoreFeature.DISCOUNTS,
        StoreFeature.LOCATIONS,
        StoreFeature.SUBSCRIPTION,
        StoreFeature.STORE_PROFILE,
    }
)

# Every feature, for the PAID tier.
ALL_FEATURES: frozenset[StoreFeature] = frozenset(StoreFeature)


def features_for_tier(tier: StoreTier) -> frozenset[StoreFeature]:
    return ALL_FEATURES if tier is StoreTier.PAID else FREE_TIER_FEATURES


def tier_allows(tier: StoreTier, feature: StoreFeature) -> bool:
    return feature in features_for_tier(tier)
