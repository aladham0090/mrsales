"""RBAC matrix for the V1.0.0.5 permissions and the new delivery-agent role.

`POS_SHIFT_MANAGE` rides with the cashier tier; `DELIVERY_DISPATCH_HANDLE`
belongs to the dedicated delivery-agent role and to managers upward. The
delivery-agent role is deliberately NOT a superset of the employee role.
"""

from __future__ import annotations

from app.core.enums import Role
from app.core.permissions import (
    Permission,
    permissions_for,
    role_has_permission,
)


def test_pos_shift_manage_follows_the_cashier_tier():
    for role in (
        Role.STORE_EMPLOYEE,
        Role.STORE_MANAGER,
        Role.STORE_OWNER,
        Role.PLATFORM_ADMIN,
    ):
        assert role_has_permission(role, Permission.POS_SHIFT_MANAGE)
    assert not role_has_permission(
        Role.STORE_DELIVERY_AGENT, Permission.POS_SHIFT_MANAGE
    )
    assert not role_has_permission(Role.CUSTOMER, Permission.POS_SHIFT_MANAGE)


def test_delivery_dispatch_handle_belongs_to_agent_and_managers():
    for role in (
        Role.STORE_DELIVERY_AGENT,
        Role.STORE_MANAGER,
        Role.STORE_OWNER,
        Role.PLATFORM_ADMIN,
    ):
        assert role_has_permission(role, Permission.DELIVERY_DISPATCH_HANDLE)
    # A plain cashier does not run the delivery board.
    assert not role_has_permission(
        Role.STORE_EMPLOYEE, Permission.DELIVERY_DISPATCH_HANDLE
    )
    assert not role_has_permission(
        Role.CUSTOMER, Permission.DELIVERY_DISPATCH_HANDLE
    )


def test_delivery_agent_role_is_minimal_not_an_employee_superset():
    agent = permissions_for(Role.STORE_DELIVERY_AGENT)
    assert agent == {
        Permission.ORDER_READ,
        Permission.DELIVERY_DISPATCH_HANDLE,
    }
    # It must NOT carry cashier / product powers.
    assert Permission.POS_ORDER_CREATE not in agent
    assert Permission.PRODUCT_READ not in agent
    assert Permission.ORDER_UPDATE_STATUS not in agent


def test_pos_shift_manage_is_a_write_permission():
    from app.core.permissions import WRITE_PERMISSIONS

    assert Permission.POS_SHIFT_MANAGE in WRITE_PERMISSIONS
    assert Permission.DELIVERY_DISPATCH_HANDLE in WRITE_PERMISSIONS
