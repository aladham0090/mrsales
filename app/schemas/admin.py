"""Admin dashboard round: the platform-wide super-admin surface.

A separate identity context from customer/store_user (Section 6) — see
`AuthContextType.PLATFORM_ADMIN` and `app.dependencies.require_admin`.
Every response here is deliberately unscoped by store_id; that is the whole
point of this surface, unlike every other report in this codebase.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.core.enums import StoreStatus, SubscriptionStatus


class AdminLoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    email: EmailStr
    password: str = Field(min_length=1, max_length=200)


class AdminTokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in_seconds: int


class Paged(BaseModel):
    """Same row-limit/download contract as the SQL reporting round's
    `business_report.Paged` — repeated here rather than imported so this
    module has no dependency on a single-tenant report schema module."""

    total: int
    limit: int
    offset: int
    truncated: bool


# --- Dashboard overview ------------------------------------------------------


class SubscriptionMixRow(BaseModel):
    plan_code: str
    plan_name: str
    store_count: int
    monthly_value: Decimal


class AdminOverviewResponse(BaseModel):
    total_stores: int
    active_stores: int
    total_users: int
    total_customers: int
    total_store_users: int
    orders_30d: int
    revenue_30d: Decimal
    subscription_mix: list[SubscriptionMixRow]


# --- Stores directory ---------------------------------------------------------


class AdminStoreRow(BaseModel):
    id: uuid.UUID
    name: str
    owner_name: str
    owner_email: str
    status: StoreStatus
    is_active: bool
    plan_code: str | None
    plan_name: str | None
    store_user_count: int
    orders_30d: int
    created_at: datetime


class AdminStoresResponse(Paged):
    stores: list[AdminStoreRow]


class AdminStoreDetailResponse(BaseModel):
    id: uuid.UUID
    name: str
    owner_name: str
    owner_email: str
    status: StoreStatus
    is_active: bool
    business_category: str | None
    created_at: datetime
    store_user_count: int
    orders_30d: int
    revenue_30d: Decimal
    subscriptions: list[SubscriptionMixRow]


# --- Users directory ------------------------------------------------------------


class AdminUserRow(BaseModel):
    id: uuid.UUID
    email: str
    kind: str  # "customer" | "store_user"
    role: str | None  # StoreUser role, None for a customer
    store_name: str | None
    is_active: bool
    created_at: datetime
    last_login_at: datetime | None


class AdminUsersResponse(Paged):
    users: list[AdminUserRow]


# --- Billing & Subscriptions -----------------------------------------------------


class AdminBillingResponse(BaseModel):
    """"MRR" here is a subscription-value rollup of currently-ACTIVE/TRIALING
    rows, not a reconciled payment-gateway figure — no payment integration
    exists (app/integrations/payments/ is still an empty scaffold)."""

    active_subscription_value: Decimal
    paid_store_count: int
    free_store_count: int
    expiring_within_7_days: int
    past_due_count: int
    cancelled_30d: int
    mix: list[SubscriptionMixRow]


class AdminSubscriptionRow(BaseModel):
    store_id: uuid.UUID
    store_name: str
    plan_code: str
    plan_name: str
    status: SubscriptionStatus
    start_at: datetime
    end_at: datetime | None
    renewal_at: datetime | None


class AdminSubscriptionsResponse(Paged):
    subscriptions: list[AdminSubscriptionRow]


# --- Security & Audit --------------------------------------------------------------


class AdminAuditRow(BaseModel):
    id: uuid.UUID
    actor_user_id: uuid.UUID | None
    actor_email: str | None
    store_id: uuid.UUID | None
    store_name: str | None
    action: str
    entity_type: str | None
    entity_id: uuid.UUID | None
    ip_address: str | None
    created_at: datetime


class AdminAuditResponse(Paged):
    entries: list[AdminAuditRow]
