"""Admin dashboard round: composes AdminReportRepository rows into responses.

Every figure here is a deterministic SQL aggregate, same rule as every other
report service in this codebase - the admin dashboard UI (and, later, any
AI layer) may narrate this data but must never invent or recompute it.
"""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import NotFoundException
from app.repositories.admin_report_repository import AdminReportRepository
from app.schemas.admin import (
    AdminAuditResponse,
    AdminAuditRow,
    AdminBillingResponse,
    AdminOverviewResponse,
    AdminStoreDetailResponse,
    AdminStoreRow,
    AdminStoresResponse,
    AdminSubscriptionRow,
    AdminSubscriptionsResponse,
    AdminUserRow,
    AdminUsersResponse,
    SubscriptionMixRow,
)


class AdminReportService:
    def __init__(self, session: AsyncSession) -> None:
        self._repo = AdminReportRepository(session)

    # --- #1 Dashboard overview -----------------------------------------

    async def overview(self) -> AdminOverviewResponse:
        stores = await self._repo.store_counts()
        users = await self._repo.user_counts()
        orders = await self._repo.combined_orders_30d()
        mix = await self._repo.subscription_mix()
        return AdminOverviewResponse(
            total_stores=stores.total_stores,
            active_stores=stores.active_stores,
            total_users=users.total_users,
            total_customers=users.total_customers,
            total_store_users=users.total_store_users,
            orders_30d=orders.order_count,
            revenue_30d=orders.revenue,
            subscription_mix=[_mix_row(r) for r in mix],
        )

    # --- #2 Stores directory --------------------------------------------

    async def list_stores(
        self, *, search: str | None, limit: int, offset: int
    ) -> AdminStoresResponse:
        rows, total = await self._repo.list_stores(
            search=search, limit=limit, offset=offset
        )
        return AdminStoresResponse(
            total=total,
            limit=limit,
            offset=offset,
            truncated=offset + len(rows) < total,
            stores=[
                AdminStoreRow(
                    id=r.id,
                    name=r.name,
                    owner_name=r.owner_name,
                    owner_email=r.owner_email,
                    status=r.status,
                    is_active=r.is_active,
                    plan_code=r.plan_code,
                    plan_name=r.plan_name,
                    store_user_count=r.store_user_count,
                    orders_30d=r.orders_30d,
                    created_at=r.created_at,
                )
                for r in rows
            ],
        )

    async def store_detail(self, store_id: uuid.UUID) -> AdminStoreDetailResponse:
        row = await self._repo.store_detail(store_id)
        if row is None:
            raise NotFoundException("Store not found", error_code="STORE_NOT_FOUND")
        store_user_count = await self._repo.store_user_count(store_id)
        orders = await self._repo.store_orders_30d(store_id)
        subs = await self._repo.store_subscriptions(store_id)
        return AdminStoreDetailResponse(
            id=row.id,
            name=row.name,
            owner_name=row.owner_name,
            owner_email=row.owner_email,
            status=row.status,
            is_active=row.is_active,
            business_category=row.business_category,
            created_at=row.created_at,
            store_user_count=store_user_count,
            orders_30d=orders.order_count,
            revenue_30d=orders.revenue,
            subscriptions=[_mix_row(r) for r in subs],
        )

    # --- #3 Users directory ------------------------------------------------

    async def list_users(
        self, *, search: str | None, limit: int, offset: int
    ) -> AdminUsersResponse:
        rows, total = await self._repo.list_users(
            search=search, limit=limit, offset=offset
        )
        return AdminUsersResponse(
            total=total,
            limit=limit,
            offset=offset,
            truncated=offset + len(rows) < total,
            users=[
                AdminUserRow(
                    id=r.id,
                    email=r.email,
                    kind=r.kind,
                    role=r.role.value if hasattr(r.role, "value") else r.role,
                    store_name=r.store_name,
                    is_active=r.is_active,
                    created_at=r.created_at,
                    last_login_at=r.last_login_at,
                )
                for r in rows
            ],
        )

    # --- #4 Billing & Subscriptions -----------------------------------------

    async def billing(self) -> AdminBillingResponse:
        summary = await self._repo.billing_summary()
        mix = await self._repo.subscription_mix()
        return AdminBillingResponse(
            active_subscription_value=summary["active_subscription_value"],
            paid_store_count=summary["paid_store_count"],
            free_store_count=summary["free_store_count"],
            expiring_within_7_days=summary["expiring_within_7_days"],
            past_due_count=summary["past_due_count"],
            cancelled_30d=summary["cancelled_30d"],
            mix=[_mix_row(r) for r in mix],
        )

    async def list_subscriptions(
        self, *, limit: int, offset: int
    ) -> AdminSubscriptionsResponse:
        rows, total = await self._repo.list_subscriptions(limit=limit, offset=offset)
        return AdminSubscriptionsResponse(
            total=total,
            limit=limit,
            offset=offset,
            truncated=offset + len(rows) < total,
            subscriptions=[
                AdminSubscriptionRow(
                    store_id=r.store_id,
                    store_name=r.store_name,
                    plan_code=r.plan_code,
                    plan_name=r.plan_name,
                    status=r.status,
                    start_at=r.start_at,
                    end_at=r.end_at,
                    renewal_at=r.renewal_at,
                )
                for r in rows
            ],
        )

    # --- #5 Security & Audit --------------------------------------------------

    async def list_audit(
        self,
        *,
        actor_email: str | None,
        action: str | None,
        start: datetime | None,
        end: datetime | None,
        limit: int,
        offset: int,
    ) -> AdminAuditResponse:
        rows, total = await self._repo.list_audit(
            actor_email=actor_email,
            action=action,
            start=start,
            end=end,
            limit=limit,
            offset=offset,
        )
        return AdminAuditResponse(
            total=total,
            limit=limit,
            offset=offset,
            truncated=offset + len(rows) < total,
            entries=[
                AdminAuditRow(
                    id=r.id,
                    actor_user_id=r.actor_user_id,
                    actor_email=r.actor_email,
                    store_id=r.store_id,
                    store_name=r.store_name,
                    action=r.action.value if hasattr(r.action, "value") else r.action,
                    entity_type=r.entity_type,
                    entity_id=r.entity_id,
                    ip_address=str(r.ip_address) if r.ip_address else None,
                    created_at=r.created_at,
                )
                for r in rows
            ],
        )


def _mix_row(row) -> SubscriptionMixRow:
    return SubscriptionMixRow(
        plan_code=row.plan_code,
        plan_name=row.plan_name,
        store_count=row.store_count,
        monthly_value=row.monthly_value,
    )
