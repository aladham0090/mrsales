"""RBAC permission matrix (Section 8 / 29).

Routes require a *permission*, never a role name, so adding or re-scoping a role
is a single-table change.
"""

from __future__ import annotations

from enum import StrEnum

from app.core.enums import Role


class Permission(StrEnum):
    STORE_MANAGE = "store:manage"
    STORE_USER_MANAGE = "store_user:manage"
    PRODUCT_READ = "product:read"
    PRODUCT_WRITE = "product:write"
    PRODUCT_DELETE = "product:delete"
    LOCATION_WRITE = "location:write"
    DISCOUNT_WRITE = "discount:write"
    DELIVERY_WRITE = "delivery:write"
    ORDER_READ = "order:read"
    ORDER_UPDATE_STATUS = "order:update_status"
    REPORT_READ = "report:read"
    SUBSCRIPTION_MANAGE = "subscription:manage"
    PLATFORM_MANAGE_STORES = "platform:manage_stores"
    PURCHASE_ORDER_READ = "purchase_order:read"
    PURCHASE_ORDER_MANAGE = "purchase_order:manage"
    INVENTORY_ADJUST = "inventory:adjust"


_STORE_EMPLOYEE: frozenset[Permission] = frozenset(
    {
        Permission.PRODUCT_READ,
        Permission.ORDER_READ,
        Permission.ORDER_UPDATE_STATUS,
        Permission.PURCHASE_ORDER_READ,
    }
)

_STORE_MANAGER: frozenset[Permission] = _STORE_EMPLOYEE | frozenset(
    {
        Permission.PRODUCT_WRITE,
        Permission.PRODUCT_DELETE,
        Permission.LOCATION_WRITE,
        Permission.DISCOUNT_WRITE,
        Permission.REPORT_READ,
        Permission.INVENTORY_ADJUST,
    }
)

_STORE_OWNER: frozenset[Permission] = _STORE_MANAGER | frozenset(
    {
        Permission.STORE_MANAGE,
        Permission.STORE_USER_MANAGE,
        Permission.DELIVERY_WRITE,
        Permission.SUBSCRIPTION_MANAGE,
        # Purchasing commits real money, so it sits above the product:write
        # tier: OWNER (+ PLATFORM_ADMIN) only, never MANAGER/EMPLOYEE.
        Permission.PURCHASE_ORDER_MANAGE,
    }
)

_PLATFORM_ADMIN: frozenset[Permission] = _STORE_OWNER | frozenset(
    {Permission.PLATFORM_MANAGE_STORES}
)

ROLE_PERMISSIONS: dict[Role, frozenset[Permission]] = {
    Role.PLATFORM_ADMIN: _PLATFORM_ADMIN,
    Role.STORE_OWNER: _STORE_OWNER,
    Role.STORE_MANAGER: _STORE_MANAGER,
    Role.STORE_EMPLOYEE: _STORE_EMPLOYEE,
    Role.CUSTOMER: frozenset(),  # customers own no store-side permission
}

# Permissions that mutate tenant data: additionally require an ACTIVE store
# (Section 48 — a deactivated store is read-only).
WRITE_PERMISSIONS: frozenset[Permission] = frozenset(
    {
        Permission.STORE_MANAGE,
        Permission.STORE_USER_MANAGE,
        Permission.PRODUCT_WRITE,
        Permission.PRODUCT_DELETE,
        Permission.LOCATION_WRITE,
        Permission.DISCOUNT_WRITE,
        Permission.DELIVERY_WRITE,
        Permission.ORDER_UPDATE_STATUS,
        Permission.SUBSCRIPTION_MANAGE,
        Permission.PURCHASE_ORDER_MANAGE,
        Permission.INVENTORY_ADJUST,
    }
)


def role_has_permission(role: Role, permission: Permission) -> bool:
    return permission in ROLE_PERMISSIONS.get(role, frozenset())


def permissions_for(role: Role) -> frozenset[Permission]:
    return ROLE_PERMISSIONS.get(role, frozenset())
