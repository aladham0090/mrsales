"""Subscription and plan data access — Section 17.

Plan pricing lives only in `subscription_plans`; nothing here hard-codes a price.
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from datetime import datetime, timezone

from sqlalchemy import or_, select
from sqlalchemy.orm import selectinload

from app.core.enums import SubscriptionStatus
from app.models.subscription import Subscription, SubscriptionPlan
from app.repositories.base import BaseRepository, TenantRepository


class SubscriptionPlanRepository(BaseRepository[SubscriptionPlan]):
    """Plans are platform-global catalogue data, not store-owned."""

    model = SubscriptionPlan

    async def get_by_code(self, code: str) -> SubscriptionPlan | None:
        stmt = select(SubscriptionPlan).where(SubscriptionPlan.code == code.strip())
        return await self._first(stmt)

    async def list_active(self) -> Sequence[SubscriptionPlan]:
        stmt = (
            select(SubscriptionPlan)
            .where(SubscriptionPlan.is_active.is_(True))
            .order_by(SubscriptionPlan.price)
        )
        return await self._all(stmt)


class SubscriptionRepository(TenantRepository[Subscription]):
    model = Subscription

    async def get_for_store(
        self, subscription_id: uuid.UUID, store_id: uuid.UUID
    ) -> Subscription | None:
        stmt = (
            select(Subscription)
            .where(Subscription.id == subscription_id, Subscription.store_id == store_id)
            .options(selectinload(Subscription.plan))
        )
        return await self._first(stmt)

    async def get_current(self, store_id: uuid.UUID) -> Subscription | None:
        """The store's live subscription: ACTIVE or TRIALING, still in window."""
        now = datetime.now(timezone.utc)
        stmt = (
            select(Subscription)
            .where(
                Subscription.store_id == store_id,
                Subscription.status.in_(
                    [SubscriptionStatus.ACTIVE, SubscriptionStatus.TRIALING]
                ),
                Subscription.start_at <= now,
                or_(Subscription.end_at.is_(None), Subscription.end_at > now),
            )
            .options(selectinload(Subscription.plan))
            .order_by(Subscription.start_at.desc())
        )
        return await self._first(stmt)

    async def list_for_store(
        self, store_id: uuid.UUID, *, limit: int = 50, offset: int = 0
    ) -> Sequence[Subscription]:
        stmt = (
            select(Subscription)
            .where(Subscription.store_id == store_id)
            .options(selectinload(Subscription.plan))
            .order_by(Subscription.start_at.desc())
            .limit(limit)
            .offset(offset)
        )
        return await self._all(stmt)

    async def list_due_for_renewal(
        self, *, now: datetime | None = None, limit: int = 200
    ) -> Sequence[Subscription]:
        """Feeds the subscription-check background job (Section 41)."""
        reference = now or datetime.now(timezone.utc)
        stmt = (
            select(Subscription)
            .where(
                Subscription.status.in_(
                    [SubscriptionStatus.ACTIVE, SubscriptionStatus.TRIALING]
                ),
                Subscription.renewal_at.is_not(None),
                Subscription.renewal_at <= reference,
            )
            .limit(limit)
        )
        return await self._all(stmt)
