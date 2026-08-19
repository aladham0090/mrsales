"""Discount data access — Section 12.

The two operations that matter here are:

* `consume_usage()` — a single conditional UPDATE, never read-check-write, so
  concurrent checkouts cannot oversell a limited-use discount;
* `create_ladder_step()` / `advance_ladder_step()` — conditional writes guarded by
  the `(session_id, product_id)` unique constraint, so a duplicated tool call
  cannot double-escalate.
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from datetime import datetime, timezone

from sqlalchemy import and_, or_, select, update

from app.models.discount import Discount, SessionDiscountStep
from app.repositories.base import BaseRepository, TenantRepository


class DiscountRepository(TenantRepository[Discount]):
    model = Discount

    async def list_for_store(
        self,
        store_id: uuid.UUID,
        *,
        limit: int = 50,
        offset: int = 0,
        include_inactive: bool = True,
    ) -> Sequence[Discount]:
        stmt = select(Discount).where(Discount.store_id == store_id)
        if not include_inactive:
            stmt = stmt.where(Discount.is_active.is_(True))
        stmt = stmt.order_by(Discount.created_at.desc()).limit(limit).offset(offset)
        return await self._all(stmt)

    async def list_applicable(
        self,
        store_id: uuid.UUID,
        product_ids: Sequence[uuid.UUID],
        *,
        now: datetime | None = None,
    ) -> Sequence[Discount]:
        """Candidate discounts for a cart (ARCHITECTURE.md section 7 step 1).

        Returns product-specific rows for the given products plus store-wide rows
        (`product_id IS NULL`). Selection between them is PricingService's job —
        a repository does not decide business rules.
        """
        reference = now or datetime.now(timezone.utc)
        scope = [Discount.product_id.is_(None)]
        if product_ids:
            scope.append(Discount.product_id.in_(list(product_ids)))
        stmt = select(Discount).where(
            Discount.store_id == store_id,
            Discount.is_active.is_(True),
            Discount.start_at <= reference,
            or_(Discount.end_at.is_(None), Discount.end_at > reference),
            or_(
                Discount.max_uses.is_(None),
                Discount.current_uses < Discount.max_uses,
            ),
            or_(*scope),
        )
        return await self._all(stmt)

    async def list_active_public(
        self,
        store_id: uuid.UUID,
        *,
        product_id: uuid.UUID | None = None,
        now: datetime | None = None,
    ) -> Sequence[Discount]:
        """Discounts a customer/agent may be told about: active and in-window."""
        reference = now or datetime.now(timezone.utc)
        stmt = select(Discount).where(
            Discount.store_id == store_id,
            Discount.is_active.is_(True),
            Discount.start_at <= reference,
            or_(Discount.end_at.is_(None), Discount.end_at > reference),
            or_(
                Discount.max_uses.is_(None),
                Discount.current_uses < Discount.max_uses,
            ),
        )
        if product_id is not None:
            stmt = stmt.where(
                or_(Discount.product_id == product_id, Discount.product_id.is_(None))
            )
        return await self._all(stmt.order_by(Discount.created_at.desc()))

    async def get_ladder_for_product(
        self,
        store_id: uuid.UUID,
        product_id: uuid.UUID,
        *,
        now: datetime | None = None,
    ) -> Discount | None:
        """The store-configured negotiation ladder applicable to one product."""
        reference = now or datetime.now(timezone.utc)
        stmt = (
            select(Discount)
            .where(
                Discount.store_id == store_id,
                Discount.is_active.is_(True),
                Discount.steps.is_not(None),
                Discount.max_step.is_not(None),
                Discount.start_at <= reference,
                or_(Discount.end_at.is_(None), Discount.end_at > reference),
                or_(Discount.product_id == product_id, Discount.product_id.is_(None)),
            )
            # A ladder configured for this exact product wins over a store-wide
            # one, matching the pricing specificity rule.
            .order_by(Discount.product_id.is_(None), Discount.created_at.desc())
        )
        return await self._first(stmt)

    async def consume_usage(
        self, discount_id: uuid.UUID, store_id: uuid.UUID, *, now: datetime | None = None
    ) -> bool:
        """Atomically claim one use. Returns False if unavailable/exhausted.

        Section 12: this is a single conditional UPDATE checked by rowcount, NOT
        a read-check-write. It runs inside the order transaction, so a rolled
        back order never consumes usage.
        """
        reference = now or datetime.now(timezone.utc)
        stmt = (
            update(Discount)
            .where(
                Discount.id == discount_id,
                Discount.store_id == store_id,
                Discount.is_active.is_(True),
                Discount.start_at <= reference,
                or_(Discount.end_at.is_(None), Discount.end_at > reference),
                or_(
                    Discount.max_uses.is_(None),
                    Discount.current_uses < Discount.max_uses,
                ),
            )
            .values(current_uses=Discount.current_uses + 1)
        )
        result = await self._session.execute(stmt)
        return (result.rowcount or 0) == 1

    async def release_usage(self, discount_id: uuid.UUID, store_id: uuid.UUID) -> bool:
        """Give a use back (order cancelled before fulfilment).

        Guarded so the counter can never go below zero.
        """
        stmt = (
            update(Discount)
            .where(
                Discount.id == discount_id,
                Discount.store_id == store_id,
                Discount.current_uses > 0,
            )
            .values(current_uses=Discount.current_uses - 1)
        )
        result = await self._session.execute(stmt)
        return (result.rowcount or 0) == 1


class SessionDiscountStepRepository(BaseRepository[SessionDiscountStep]):
    """Per-session ladder position (Section 12).

    Scoped by `session_id`, which is itself owned by exactly one customer, so the
    tenancy check for this table is "does this session belong to the caller",
    enforced in ChatService/DiscountService.
    """

    model = SessionDiscountStep

    async def get(
        self, session_id: uuid.UUID, product_id: uuid.UUID
    ) -> SessionDiscountStep | None:
        stmt = select(SessionDiscountStep).where(
            SessionDiscountStep.session_id == session_id,
            SessionDiscountStep.product_id == product_id,
        )
        return await self._first(stmt)

    async def list_for_session(
        self, session_id: uuid.UUID
    ) -> Sequence[SessionDiscountStep]:
        stmt = select(SessionDiscountStep).where(
            SessionDiscountStep.session_id == session_id
        )
        return await self._all(stmt)

    async def create_first_step(
        self,
        *,
        session_id: uuid.UUID,
        product_id: uuid.UUID,
        discount_id: uuid.UUID,
        step_index: int,
    ) -> SessionDiscountStep:
        """Insert the first ladder position for this (session, product).

        Raises `IntegrityError` if a row already exists — the unique constraint
        is what makes a concurrent duplicate tool call safe.
        """
        entry = SessionDiscountStep(
            session_id=session_id,
            product_id=product_id,
            discount_id=discount_id,
            current_step=step_index,
            escalation_count=1,
        )
        self._session.add(entry)
        await self._session.flush()
        return entry

    async def advance_step(
        self,
        *,
        session_id: uuid.UUID,
        product_id: uuid.UUID,
        from_step: int,
        max_step: int,
        max_escalations: int,
    ) -> bool:
        """Advance exactly one index, conditionally.

        The WHERE clause encodes every ladder invariant, so two concurrent calls
        cannot both succeed: the second sees a changed `current_step` and matches
        zero rows.
        """
        stmt = (
            update(SessionDiscountStep)
            .where(
                and_(
                    SessionDiscountStep.session_id == session_id,
                    SessionDiscountStep.product_id == product_id,
                    SessionDiscountStep.current_step == from_step,
                    SessionDiscountStep.current_step < max_step,
                    SessionDiscountStep.escalation_count < max_escalations,
                )
            )
            .values(
                current_step=SessionDiscountStep.current_step + 1,
                escalation_count=SessionDiscountStep.escalation_count + 1,
                updated_at=datetime.now(timezone.utc),
            )
        )
        result = await self._session.execute(stmt)
        return (result.rowcount or 0) == 1
