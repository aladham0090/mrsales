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
    # V1.0.0.4: advertising campaigns. A campaign spends the store's ad
    # budget and carries the store's Meta credentials, so it sits with the
    # management tier (OWNER + MANAGER), never the employee tier.
    CAMPAIGN_MANAGE = "campaign:manage"
    # V1.0.0.4: in-store point-of-sale order creation + cash handling. A
    # cashier action, so it is granted from the employee tier upward.
    POS_ORDER_CREATE = "pos_order:create"
    # V1.0.0.5: open / close your own POS shift and read its report. Same
    # cashier tier as POS_ORDER_CREATE.
    POS_SHIFT_MANAGE = "pos_shift:manage"
    # V1.0.0.5: work the store's delivery dispatch queue — see it, claim a
    # dispatch, advance it to picked-up / delivered. Held by the dedicated
    # delivery-agent role and by managers (who watch the board).
    DELIVERY_DISPATCH_HANDLE = "delivery_dispatch:handle"
    # V1.0.0.7 round 2: turn a store's WhatsApp/social connectors on or off.
    # Configuring a customer-facing channel is an owner-level decision, same
    # tier as STORE_MANAGE.
    CONNECTOR_MANAGE = "connector:manage"
    # V1.0.0.7 round 2: view/set salaries and overtime, and run payroll
    # lookups. Salary data is money + sensitive personal data, so it sits at
    # the same OWNER-only tier as PURCHASE_ORDER_MANAGE — never MANAGER or
    # EMPLOYEE, even though employees hold POS_SHIFT_MANAGE (their own
    # shift), which HR reads from but does not expose to them.
    HR_MANAGE = "hr:manage"
    # SQL reporting round: expenses, Profit & Loss, and the payables/receivables
    # payments report all expose real money figures beyond what REPORT_READ
    # already shows (sales/inventory/purchasing volume). Same OWNER-only tier
    # as HR_MANAGE / PURCHASE_ORDER_MANAGE.
    FINANCE_REPORT_READ = "finance_report:read"
    # Entering/editing an expense is itself a financial record, same tier as
    # reading the reports built from it.
    EXPENSE_MANAGE = "expense:manage"


# V1.0.0.5: a courier bound to one store. Deliberately NOT a superset of
# _STORE_EMPLOYEE — it grants only what a delivery agent needs.
_STORE_DELIVERY_AGENT: frozenset[Permission] = frozenset(
    {
        Permission.ORDER_READ,
        Permission.DELIVERY_DISPATCH_HANDLE,
    }
)

_STORE_EMPLOYEE: frozenset[Permission] = frozenset(
    {
        Permission.PRODUCT_READ,
        Permission.ORDER_READ,
        Permission.ORDER_UPDATE_STATUS,
        Permission.PURCHASE_ORDER_READ,
        Permission.POS_ORDER_CREATE,
        Permission.POS_SHIFT_MANAGE,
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
        Permission.CAMPAIGN_MANAGE,
        Permission.DELIVERY_DISPATCH_HANDLE,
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
        Permission.CONNECTOR_MANAGE,
        Permission.HR_MANAGE,
        Permission.FINANCE_REPORT_READ,
        Permission.EXPENSE_MANAGE,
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
    # Same permission set as STORE_EMPLOYEE for now (see Role.STORE_CASHIER)
    # — a distinct tier for Cashier permissions is a later round.
    Role.STORE_CASHIER: _STORE_EMPLOYEE,
    Role.STORE_DELIVERY_AGENT: _STORE_DELIVERY_AGENT,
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
        Permission.CAMPAIGN_MANAGE,
        Permission.POS_ORDER_CREATE,
        Permission.POS_SHIFT_MANAGE,
        Permission.DELIVERY_DISPATCH_HANDLE,
        Permission.CONNECTOR_MANAGE,
        Permission.HR_MANAGE,
        Permission.EXPENSE_MANAGE,
    }
)


def role_has_permission(role: Role, permission: Permission) -> bool:
    return permission in ROLE_PERMISSIONS.get(role, frozenset())


def permissions_for(role: Role) -> frozenset[Permission]:
    return ROLE_PERMISSIONS.get(role, frozenset())
