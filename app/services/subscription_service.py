"""SubscriptionService — Section 17.

Plan pricing lives only in `subscription_plans`; a store chooses a plan by
`code`, never by supplying a price. `subscription:manage` (owner-only, per the
Section 8 permission matrix) gates every store-side write.
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from datetime import datetime, timedelta, timezone

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.entitlements import StoreFeature, features_for_tier
from app.core.enums import AuditAction, StoreTier, SubscriptionStatus
from app.core.exceptions import BusinessRuleException, NotFoundException
from app.core.security import AuthContext
from app.models.subscription import Subscription, SubscriptionPlan
from app.repositories.audit_repository import AuditRepository
from app.repositories.subscription_repository import (
    SubscriptionPlanRepository,
    SubscriptionRepository,
)


class SubscriptionPlanNotFoundException(NotFoundException):
    error_code = "SUBSCRIPTION_PLAN_NOT_FOUND"
    default_message = "Subscription plan was not found"


class SubscriptionNotFoundException(NotFoundException):
    error_code = "SUBSCRIPTION_NOT_FOUND"
    default_message = "Subscription was not found"


class SubscriptionService:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._plans = SubscriptionPlanRepository(session)
        self._subscriptions = SubscriptionRepository(session)
        self._audit = AuditRepository(session)

    # --- plan catalogue (public) ---------------------------------------------

    async def list_active_plans(self) -> Sequence[SubscriptionPlan]:
        return await self._plans.list_active()

    # --- store-side ---------------------------------------------------------

    async def get_current_for_own_store(
        self, auth: AuthContext
    ) -> Subscription | None:
        return await self._subscriptions.get_current(auth.require_store_id())

    # --- tier / entitlements (V1.0.0.4) ------------------------------------

    async def get_effective_tier(self, auth: AuthContext) -> StoreTier:
        """PAID when the store has a live (ACTIVE/TRIALING, in-window)
        subscription; FREE otherwise. This is the single definition of
        "free" — there is no `tier` column on the plan."""
        current = await self._subscriptions.get_current(auth.require_store_id())
        return StoreTier.PAID if current is not None else StoreTier.FREE

    async def get_entitlements(
        self, auth: AuthContext
    ) -> tuple[StoreTier, frozenset[StoreFeature]]:
        """The tier plus the set of store-drawer features it unlocks — what
        `GET /stores/me/entitlements` returns and what the paid-feature guard
        checks against."""
        tier = await self.get_effective_tier(auth)
        return tier, features_for_tier(tier)

    async def list_for_own_store(
        self, auth: AuthContext, *, limit: int = 50, offset: int = 0
    ) -> Sequence[Subscription]:
        return await self._subscriptions.list_for_store(
            auth.require_store_id(), limit=limit, offset=offset
        )

    async def subscribe(
        self,
        auth: AuthContext,
        plan_code: str,
        *,
        ip_address: str | None = None,
    ) -> Subscription:
        """Start a new subscription to `plan_code`.

        A store may hold only one live (ACTIVE/TRIALING, in-window)
        subscription at a time; subscribing to a new plan while one is live
        is rejected rather than silently stacking two billing relationships —
        the caller must cancel first.
        """
        store_id = auth.require_store_id()
        plan = await self._plans.get_by_code(plan_code)
        if plan is None or not plan.is_active:
            raise SubscriptionPlanNotFoundException()

        current = await self._subscriptions.get_current(store_id)
        if current is not None:
            raise BusinessRuleException(
                "This store already has an active subscription; cancel it first",
                error_code="SUBSCRIPTION_ALREADY_ACTIVE",
            )

        now = datetime.now(timezone.utc)
        subscription = Subscription(
            store_id=store_id,
            plan_id=plan.id,
            status=SubscriptionStatus.TRIALING,
            start_at=now,
            renewal_at=now + timedelta(days=plan.billing_period_days),
        )
        await self._subscriptions.add_and_flush(subscription)
        await self._audit.record(
            action=AuditAction.SUBSCRIPTION_CHANGED,
            actor_user_id=auth.user_id,
            store_id=store_id,
            entity_type="subscription",
            entity_id=subscription.id,
            metadata={"plan_code": plan.code, "action": "subscribed"},
            ip_address=ip_address,
        )
        await self._session.commit()
        subscription.plan = plan
        return subscription

    async def cancel_own_subscription(
        self,
        auth: AuthContext,
        subscription_id: uuid.UUID,
        *,
        ip_address: str | None = None,
    ) -> Subscription:
        """Ends the subscription now. Historical row is kept, never deleted."""
        store_id = auth.require_store_id()
        subscription = await self._get_owned(subscription_id, store_id)
        if subscription.status in {
            SubscriptionStatus.CANCELLED,
            SubscriptionStatus.EXPIRED,
        }:
            raise BusinessRuleException(
                "This subscription is already ended",
                error_code="SUBSCRIPTION_ALREADY_ENDED",
            )

        now = datetime.now(timezone.utc)
        await self._subscriptions.update_fields(
            subscription,
            {
                "status": SubscriptionStatus.CANCELLED,
                "end_at": now,
                "renewal_at": None,
            },
        )
        await self._audit.record(
            action=AuditAction.SUBSCRIPTION_CHANGED,
            actor_user_id=auth.user_id,
            store_id=store_id,
            entity_type="subscription",
            entity_id=subscription.id,
            metadata={"action": "cancelled"},
            ip_address=ip_address,
        )
        await self._session.commit()
        return subscription

    # --- internals ------------------------------------------------------------

    async def _get_owned(
        self, subscription_id: uuid.UUID, store_id: uuid.UUID
    ) -> Subscription:
        subscription = await self._subscriptions.get_for_store(
            subscription_id, store_id
        )
        if subscription is None:
            raise SubscriptionNotFoundException()
        return subscription
