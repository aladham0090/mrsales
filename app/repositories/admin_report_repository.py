"""Admin dashboard round: platform-wide queries with NO store_id filter.

Every other repository in this codebase (`TenantRepository` and its
subclasses) exists to enforce tenant scoping. This one is the deliberate
exception - the whole point of the admin surface is cross-tenant
visibility, so nothing here inherits `TenantRepository` and no method takes
a `store_id` to scope by. It is reached only through `require_admin`
(Section 6 context check), never through a store_user token.
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from datetime import datetime, timedelta, timezone

from sqlalchemy import Row, func, literal, or_, select

from app.core.enums import OrderStatus, PosOrderStatus, SubscriptionStatus
from app.models.audit_log import AuditLog
from app.models.customer import Customer
from app.models.order import Order
from app.models.pos_order import PosOrder
from app.models.store import Store
from app.models.store_user import StoreUser
from app.models.subscription import Subscription, SubscriptionPlan
from app.models.user import User
from app.repositories.base import BaseRepository

_REVENUE_STATUSES = (
    OrderStatus.CONFIRMED,
    OrderStatus.PROCESSING,
    OrderStatus.OUT_FOR_DELIVERY,
    OrderStatus.DELIVERED,
)


def _now() -> datetime:
    return datetime.now(timezone.utc)


class AdminReportRepository(BaseRepository[Store]):
    model = Store

    # --- #1 Dashboard overview -----------------------------------------

    async def store_counts(self) -> Row:
        stmt = select(
            func.count(Store.id).label("total_stores"),
            func.count(Store.id).filter(Store.is_active.is_(True)).label(
                "active_stores"
            ),
        )
        return (await self._session.execute(stmt)).one()

    async def user_counts(self) -> Row:
        stmt = select(
            func.count(func.distinct(User.id)).label("total_users"),
            func.count(func.distinct(Customer.id)).label("total_customers"),
            func.count(func.distinct(StoreUser.id)).label("total_store_users"),
        ).select_from(
            User.__table__.outerjoin(
                Customer.__table__, Customer.user_id == User.id
            ).outerjoin(StoreUser.__table__, StoreUser.user_id == User.id)
        )
        return (await self._session.execute(stmt)).one()

    async def combined_orders_30d(self) -> Row:
        since = _now() - timedelta(days=30)
        online = select(
            func.count(Order.id).label("order_count"),
            func.coalesce(func.sum(Order.total), 0).label("revenue"),
        ).where(Order.status.in_(_REVENUE_STATUSES), Order.created_at >= since)
        pos = select(
            func.count(PosOrder.id).label("order_count"),
            func.coalesce(func.sum(PosOrder.total), 0).label("revenue"),
        ).where(
            PosOrder.status == PosOrderStatus.COMPLETED, PosOrder.created_at >= since
        )
        online_row = (await self._session.execute(online)).one()
        pos_row = (await self._session.execute(pos)).one()
        stmt = select(
            (literal(online_row.order_count) + literal(pos_row.order_count)).label(
                "order_count"
            ),
            (literal(online_row.revenue) + literal(pos_row.revenue)).label(
                "revenue"
            ),
        )
        return (await self._session.execute(stmt)).one()

    async def subscription_mix(self) -> Sequence[Row]:
        stmt = (
            select(
                SubscriptionPlan.code.label("plan_code"),
                SubscriptionPlan.name.label("plan_name"),
                func.count(Subscription.id).label("store_count"),
                func.coalesce(func.sum(SubscriptionPlan.price), 0).label(
                    "monthly_value"
                ),
            )
            .join(Subscription, Subscription.plan_id == SubscriptionPlan.id)
            .where(
                Subscription.status.in_(
                    (SubscriptionStatus.ACTIVE, SubscriptionStatus.TRIALING)
                )
            )
            .group_by(SubscriptionPlan.code, SubscriptionPlan.name)
        )
        return (await self._session.execute(stmt)).all()

    # --- #2 Stores directory --------------------------------------------

    async def list_stores(
        self, *, search: str | None, limit: int, offset: int
    ) -> tuple[Sequence[Row], int]:
        since = _now() - timedelta(days=30)

        active_plan = (
            select(
                Subscription.store_id.label("store_id"),
                SubscriptionPlan.code.label("code"),
                SubscriptionPlan.name.label("name"),
            )
            .join(SubscriptionPlan, Subscription.plan_id == SubscriptionPlan.id)
            .where(
                Subscription.status.in_(
                    (SubscriptionStatus.ACTIVE, SubscriptionStatus.TRIALING)
                )
            )
            .subquery()
        )

        store_user_counts = (
            select(
                StoreUser.store_id.label("store_id"),
                func.count(StoreUser.id).label("store_user_count"),
            )
            .where(StoreUser.is_active.is_(True))
            .group_by(StoreUser.store_id)
            .subquery()
        )

        order_counts = (
            select(
                Order.store_id.label("store_id"),
                func.count(Order.id).label("orders_30d"),
            )
            .where(Order.status.in_(_REVENUE_STATUSES), Order.created_at >= since)
            .group_by(Order.store_id)
            .subquery()
        )

        base = (
            select(
                Store.id,
                Store.name,
                Store.owner_name,
                User.email.label("owner_email"),
                Store.status,
                Store.is_active,
                active_plan.c.code.label("plan_code"),
                active_plan.c.name.label("plan_name"),
                func.coalesce(store_user_counts.c.store_user_count, 0).label(
                    "store_user_count"
                ),
                func.coalesce(order_counts.c.orders_30d, 0).label("orders_30d"),
                Store.created_at,
            )
            .join(User, User.id == Store.owner_user_id)
            .outerjoin(active_plan, active_plan.c.store_id == Store.id)
            .outerjoin(store_user_counts, store_user_counts.c.store_id == Store.id)
            .outerjoin(order_counts, order_counts.c.store_id == Store.id)
        )
        if search:
            like = f"%{search.strip().lower()}%"
            base = base.where(
                or_(
                    func.lower(Store.name).like(like),
                    func.lower(Store.owner_name).like(like),
                    func.lower(User.email).like(like),
                )
            )

        count_stmt = select(func.count()).select_from(base.subquery())
        total = int(await self._session.scalar(count_stmt) or 0)

        page_stmt = base.order_by(Store.created_at.desc()).limit(limit).offset(offset)
        rows = (await self._session.execute(page_stmt)).all()
        return rows, total

    async def store_detail(self, store_id: uuid.UUID) -> Row | None:
        stmt = (
            select(
                Store.id,
                Store.name,
                Store.owner_name,
                User.email.label("owner_email"),
                Store.status,
                Store.is_active,
                Store.business_category,
                Store.created_at,
            )
            .join(User, User.id == Store.owner_user_id)
            .where(Store.id == store_id)
        )
        return (await self._session.execute(stmt)).first()

    async def store_orders_30d(self, store_id: uuid.UUID) -> Row:
        since = _now() - timedelta(days=30)
        stmt = select(
            func.count(Order.id).label("order_count"),
            func.coalesce(func.sum(Order.total), 0).label("revenue"),
        ).where(
            Order.store_id == store_id,
            Order.status.in_(_REVENUE_STATUSES),
            Order.created_at >= since,
        )
        return (await self._session.execute(stmt)).one()

    async def store_user_count(self, store_id: uuid.UUID) -> int:
        stmt = select(func.count(StoreUser.id)).where(
            StoreUser.store_id == store_id, StoreUser.is_active.is_(True)
        )
        return int(await self._session.scalar(stmt) or 0)

    async def store_subscriptions(self, store_id: uuid.UUID) -> Sequence[Row]:
        stmt = (
            select(
                SubscriptionPlan.code.label("plan_code"),
                SubscriptionPlan.name.label("plan_name"),
                func.count(Subscription.id).label("store_count"),
                func.coalesce(func.sum(SubscriptionPlan.price), 0).label(
                    "monthly_value"
                ),
            )
            .join(Subscription, Subscription.plan_id == SubscriptionPlan.id)
            .where(Subscription.store_id == store_id)
            .group_by(SubscriptionPlan.code, SubscriptionPlan.name)
        )
        return (await self._session.execute(stmt)).all()

    # --- #3 Users directory ------------------------------------------------

    async def list_users(
        self, *, search: str | None, limit: int, offset: int
    ) -> tuple[Sequence[Row], int]:
        customers = select(
            User.id.label("id"),
            User.email.label("email"),
            literal("customer").label("kind"),
            literal(None).label("role"),
            literal(None).label("store_name"),
            User.is_active.label("is_active"),
            User.created_at.label("created_at"),
            User.last_login_at.label("last_login_at"),
        ).join(Customer, Customer.user_id == User.id)

        store_users = (
            select(
                User.id.label("id"),
                User.email.label("email"),
                literal("store_user").label("kind"),
                StoreUser.role.label("role"),
                Store.name.label("store_name"),
                User.is_active.label("is_active"),
                User.created_at.label("created_at"),
                User.last_login_at.label("last_login_at"),
            )
            .join(StoreUser, StoreUser.user_id == User.id)
            .join(Store, Store.id == StoreUser.store_id)
        )

        combined = customers.union_all(store_users).subquery()

        base = select(combined)
        if search:
            like = f"%{search.strip().lower()}%"
            base = base.where(func.lower(combined.c.email).like(like))

        count_stmt = select(func.count()).select_from(base.subquery())
        total = int(await self._session.scalar(count_stmt) or 0)

        page_stmt = (
            base.order_by(combined.c.created_at.desc()).limit(limit).offset(offset)
        )
        rows = (await self._session.execute(page_stmt)).all()
        return rows, total

    # --- #4 Billing & Subscriptions -----------------------------------------

    async def billing_summary(self) -> dict:
        active_value = await self._session.scalar(
            select(func.coalesce(func.sum(SubscriptionPlan.price), 0))
            .select_from(Subscription)
            .join(SubscriptionPlan, SubscriptionPlan.id == Subscription.plan_id)
            .where(
                Subscription.status.in_(
                    (SubscriptionStatus.ACTIVE, SubscriptionStatus.TRIALING)
                )
            )
        )
        paid_stores = await self._session.scalar(
            select(func.count(func.distinct(Subscription.store_id))).where(
                Subscription.status.in_(
                    (SubscriptionStatus.ACTIVE, SubscriptionStatus.TRIALING)
                )
            )
        )
        total_stores = await self._session.scalar(select(func.count(Store.id)))
        soon = _now() + timedelta(days=7)
        expiring = await self._session.scalar(
            select(func.count(Subscription.id)).where(
                Subscription.status == SubscriptionStatus.ACTIVE,
                Subscription.renewal_at.is_not(None),
                Subscription.renewal_at <= soon,
                Subscription.renewal_at >= _now(),
            )
        )
        past_due = await self._session.scalar(
            select(func.count(Subscription.id)).where(
                Subscription.status == SubscriptionStatus.PAST_DUE
            )
        )
        since_30d = _now() - timedelta(days=30)
        cancelled_30d = await self._session.scalar(
            select(func.count(Subscription.id)).where(
                Subscription.status == SubscriptionStatus.CANCELLED,
                Subscription.updated_at >= since_30d,
            )
        )
        return {
            "active_subscription_value": active_value or 0,
            "paid_store_count": paid_stores or 0,
            "free_store_count": max((total_stores or 0) - (paid_stores or 0), 0),
            "expiring_within_7_days": expiring or 0,
            "past_due_count": past_due or 0,
            "cancelled_30d": cancelled_30d or 0,
        }

    async def list_subscriptions(
        self, *, limit: int, offset: int
    ) -> tuple[Sequence[Row], int]:
        base = (
            select(
                Subscription.store_id,
                Store.name.label("store_name"),
                SubscriptionPlan.code.label("plan_code"),
                SubscriptionPlan.name.label("plan_name"),
                Subscription.status,
                Subscription.start_at,
                Subscription.end_at,
                Subscription.renewal_at,
            )
            .join(Store, Store.id == Subscription.store_id)
            .join(SubscriptionPlan, SubscriptionPlan.id == Subscription.plan_id)
        )
        count_stmt = select(func.count()).select_from(base.subquery())
        total = int(await self._session.scalar(count_stmt) or 0)
        page_stmt = (
            base.order_by(Subscription.created_at.desc()).limit(limit).offset(offset)
        )
        rows = (await self._session.execute(page_stmt)).all()
        return rows, total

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
    ) -> tuple[Sequence[Row], int]:
        base = (
            select(
                AuditLog.id,
                AuditLog.actor_user_id,
                User.email.label("actor_email"),
                AuditLog.store_id,
                Store.name.label("store_name"),
                AuditLog.action,
                AuditLog.entity_type,
                AuditLog.entity_id,
                AuditLog.ip_address,
                AuditLog.created_at,
            )
            .outerjoin(User, User.id == AuditLog.actor_user_id)
            .outerjoin(Store, Store.id == AuditLog.store_id)
        )
        if actor_email:
            base = base.where(func.lower(User.email) == actor_email.strip().lower())
        if action:
            base = base.where(AuditLog.action == action)
        if start is not None:
            base = base.where(AuditLog.created_at >= start)
        if end is not None:
            base = base.where(AuditLog.created_at <= end)

        count_stmt = select(func.count()).select_from(base.subquery())
        total = int(await self._session.scalar(count_stmt) or 0)

        page_stmt = base.order_by(AuditLog.created_at.desc()).limit(limit).offset(
            offset
        )
        rows = (await self._session.execute(page_stmt)).all()
        return rows, total
