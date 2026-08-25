"""The new permission tiers (SUPPLIER_INVENTORY_ARCHITECTURE.md section 7.5).

Pure matrix assertions, no DB: purchasing commits money, so it is OWNER-only,
strictly above the product:write tier that MANAGER holds.
"""

from __future__ import annotations

from app.core.enums import Role
from app.core.permissions import (
    WRITE_PERMISSIONS,
    Permission,
    role_has_permission,
)


def test_purchase_order_manage_is_owner_and_platform_admin_only():
    assert role_has_permission(Role.STORE_OWNER, Permission.PURCHASE_ORDER_MANAGE)
    assert role_has_permission(Role.PLATFORM_ADMIN, Permission.PURCHASE_ORDER_MANAGE)
    assert not role_has_permission(Role.STORE_MANAGER, Permission.PURCHASE_ORDER_MANAGE)
    assert not role_has_permission(
        Role.STORE_EMPLOYEE, Permission.PURCHASE_ORDER_MANAGE
    )


def test_purchase_order_read_reaches_the_employee_tier():
    for role in (
        Role.STORE_OWNER,
        Role.STORE_MANAGER,
        Role.STORE_EMPLOYEE,
        Role.PLATFORM_ADMIN,
    ):
        assert role_has_permission(role, Permission.PURCHASE_ORDER_READ)


def test_inventory_adjust_matches_the_product_write_tier():
    for role in (Role.STORE_OWNER, Role.STORE_MANAGER, Role.PLATFORM_ADMIN):
        assert role_has_permission(role, Permission.INVENTORY_ADJUST)
    assert not role_has_permission(Role.STORE_EMPLOYEE, Permission.INVENTORY_ADJUST)


def test_customers_hold_no_supplier_or_purchasing_permission():
    for permission in (
        Permission.PURCHASE_ORDER_READ,
        Permission.PURCHASE_ORDER_MANAGE,
        Permission.INVENTORY_ADJUST,
    ):
        assert not role_has_permission(Role.CUSTOMER, permission)


def test_money_committing_permissions_require_an_active_store():
    """Joining WRITE_PERMISSIONS is what applies the ACTIVE-store check."""
    assert Permission.PURCHASE_ORDER_MANAGE in WRITE_PERMISSIONS
    assert Permission.INVENTORY_ADJUST in WRITE_PERMISSIONS
    assert Permission.PURCHASE_ORDER_READ not in WRITE_PERMISSIONS
