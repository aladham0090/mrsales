"""RBAC placement of the V1.0.0.4 permissions.

`campaign:manage` is a management-tier capability (OWNER + MANAGER); a
campaign spends ad budget and holds Meta credentials. `pos_order:create` is
a cashier capability granted from the employee tier upward.
"""

from __future__ import annotations

from app.core.enums import Role
from app.core.permissions import (
    WRITE_PERMISSIONS,
    Permission,
    role_has_permission,
)


def test_campaign_manage_is_owner_and_manager_only():
    assert role_has_permission(Role.STORE_OWNER, Permission.CAMPAIGN_MANAGE)
    assert role_has_permission(Role.STORE_MANAGER, Permission.CAMPAIGN_MANAGE)
    assert role_has_permission(Role.PLATFORM_ADMIN, Permission.CAMPAIGN_MANAGE)
    assert not role_has_permission(Role.STORE_EMPLOYEE, Permission.CAMPAIGN_MANAGE)
    assert not role_has_permission(Role.CUSTOMER, Permission.CAMPAIGN_MANAGE)


def test_pos_order_create_is_employee_tier_and_up():
    for role in (
        Role.STORE_EMPLOYEE,
        Role.STORE_MANAGER,
        Role.STORE_OWNER,
        Role.PLATFORM_ADMIN,
    ):
        assert role_has_permission(role, Permission.POS_ORDER_CREATE)
    assert not role_has_permission(Role.CUSTOMER, Permission.POS_ORDER_CREATE)


def test_pos_orders_is_a_paid_feature():
    from app.core.entitlements import FREE_TIER_FEATURES, StoreFeature

    assert StoreFeature.POS_ORDERS not in FREE_TIER_FEATURES


def test_both_new_permissions_mutate_tenant_data():
    assert Permission.CAMPAIGN_MANAGE in WRITE_PERMISSIONS
    assert Permission.POS_ORDER_CREATE in WRITE_PERMISSIONS
