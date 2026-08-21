"""DiscountService — Section 12.

Two responsibilities, both security-sensitive:

1. **Store-side CRUD** with validation (percentage ceiling, non-negative prices,
   valid windows), tenant-scoped so a store user cannot touch another store's
   discounts.
2. **The negotiation ladder** (`advance_discount_step`). The AI agent may only
   request "advance"; this service decides the value, enforces one-step-at-a-time
   and one-escalation-per-(session, product), never exceeds `max_step`, and audits
   every call. The returned value always comes from the database.

Usage consumption (`consume_for_order`) is a single conditional UPDATE executed
inside the caller's transaction, so a failed order never burns a discount use.
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.enums import AuditAction, DiscountType
from app.core.exceptions import (
    BusinessRuleException,
    DiscountExhaustedException,
    DiscountNotFoundException,
    ProductNotFoundException,
    ValidationException,
)
from app.core.security import AuthContext
from app.models.discount import Discount, SessionDiscountStep
from app.repositories.audit_repository import AuditRepository
from app.repositories.discount_repository import (
    DiscountRepository,
    SessionDiscountStepRepository,
)
from app.repositories.product_repository import ProductRepository
from app.schemas.discount import (
    DiscountCreateRequest,
    DiscountUpdateRequest,
    LadderAdvanceResult,
)
from app.services.pricing_service import PricingService

# Section 12: at most one escalation per (session, product).
_MAX_ESCALATIONS_PER_SESSION_PRODUCT = 1
_ZERO = Decimal("0")


class DiscountService:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._discounts = DiscountRepository(session)
        self._steps = SessionDiscountStepRepository(session)
        self._products = ProductRepository(session)
        self._audit = AuditRepository(session)
        self._pricing = PricingService(session)

    # --- store-side CRUD ----------------------------------------------------

    async def create(
        self,
        auth: AuthContext,
        payload: DiscountCreateRequest,
        *,
        ip_address: str | None = None,
    ) -> Discount:
        store_id = auth.require_store_id()
        self._validate_value(payload.discount_type, payload.discount_value)
        steps, max_step = self._validate_ladder(payload.discount_type, payload.steps)

        if payload.product_id is not None:
            # A discount may only target a product of the caller's own store.
            product = await self._products.get_for_store(payload.product_id, store_id)
            if product is None:
                raise ProductNotFoundException()

        start_at = payload.start_at or datetime.now(timezone.utc)
        if payload.end_at is not None and payload.end_at <= start_at:
            raise ValidationException(
                "end_at must be after start_at", error_code="INVALID_DISCOUNT_WINDOW"
            )

        discount = Discount(
            store_id=store_id,
            product_id=payload.product_id,
            name=payload.name,
            description=payload.description,
            discount_type=payload.discount_type,
            discount_value=payload.discount_value,
            start_at=start_at,
            end_at=payload.end_at,
            max_uses=payload.max_uses,
            current_uses=0,
            is_active=payload.is_active,
            steps=steps,
            max_step=max_step,
        )
        await self._discounts.add_and_flush(discount)
        await self._audit.record(
            action=AuditAction.DISCOUNT_CREATED,
            actor_user_id=auth.user_id,
            store_id=store_id,
            entity_type="discount",
            entity_id=discount.id,
            metadata={
                "discount_type": payload.discount_type.value,
                "discount_value": str(payload.discount_value),
                "has_ladder": steps is not None,
            },
            ip_address=ip_address,
        )
        await self._session.commit()
        return discount

    async def update(
        self,
        auth: AuthContext,
        discount_id: uuid.UUID,
        payload: DiscountUpdateRequest,
        *,
        ip_address: str | None = None,
    ) -> Discount:
        store_id = auth.require_store_id()
        discount = await self._get_owned(discount_id, store_id)

        values = payload.model_dump(exclude_unset=True)
        if "discount_value" in values and values["discount_value"] is not None:
            self._validate_value(discount.discount_type, values["discount_value"])
        if "steps" in values:
            steps, max_step = self._validate_ladder(
                discount.discount_type, values["steps"]
            )
            values["steps"], values["max_step"] = steps, max_step

        start_at = values.get("start_at", discount.start_at)
        end_at = values.get("end_at", discount.end_at)
        if end_at is not None and start_at is not None and end_at <= start_at:
            raise ValidationException(
                "end_at must be after start_at", error_code="INVALID_DISCOUNT_WINDOW"
            )
        if (
            "max_uses" in values
            and values["max_uses"] is not None
            and values["max_uses"] < discount.current_uses
        ):
            raise BusinessRuleException(
                "max_uses cannot be lower than the uses already consumed",
                error_code="INVALID_MAX_USES",
            )

        await self._discounts.update_fields(discount, values)
        await self._audit.record(
            action=AuditAction.DISCOUNT_UPDATED,
            actor_user_id=auth.user_id,
            store_id=store_id,
            entity_type="discount",
            entity_id=discount.id,
            metadata={"fields": sorted(values.keys())},
            ip_address=ip_address,
        )
        await self._session.commit()
        return discount

    async def deactivate(
        self,
        auth: AuthContext,
        discount_id: uuid.UUID,
        *,
        ip_address: str | None = None,
    ) -> Discount:
        """Deactivation, not deletion (Section 1.13)."""
        store_id = auth.require_store_id()
        discount = await self._get_owned(discount_id, store_id)
        await self._discounts.update_fields(discount, {"is_active": False})
        await self._audit.record(
            action=AuditAction.DISCOUNT_UPDATED,
            actor_user_id=auth.user_id,
            store_id=store_id,
            entity_type="discount",
            entity_id=discount.id,
            metadata={"is_active": False},
            ip_address=ip_address,
        )
        await self._session.commit()
        return discount

    async def get(self, auth: AuthContext, discount_id: uuid.UUID) -> Discount:
        return await self._get_owned(discount_id, auth.require_store_id())

    async def list_for_store(
        self,
        auth: AuthContext,
        *,
        limit: int = 50,
        offset: int = 0,
        include_inactive: bool = True,
    ) -> tuple[Sequence[Discount], int]:
        store_id = auth.require_store_id()
        rows = await self._discounts.list_for_store(
            store_id, limit=limit, offset=offset, include_inactive=include_inactive
        )
        total = await self._discounts.count_for_store(store_id)
        return rows, total

    async def list_active_for_customer(
        self, store_id: uuid.UUID, *, product_id: uuid.UUID | None = None
    ) -> Sequence[Discount]:
        """Public read path used by the chat/AI layer (Section 24)."""
        return await self._discounts.list_active_public(store_id, product_id=product_id)

    # --- negotiation ladder (Section 12 / 24) -------------------------------

    async def advance_discount_step(
        self,
        *,
        session_id: uuid.UUID,
        store_id: uuid.UUID,
        product_id: uuid.UUID,
        actor_user_id: uuid.UUID | None,
        reason: str,
        ip_address: str | None = None,
    ) -> LadderAdvanceResult:
        """Move one step up the store-configured ladder.

        Takes no percentage or amount: the caller (including the LLM tool) may
        only request "advance". Invariants enforced here and by the DB:

        * exactly one index per call, never a skip;
        * never past `max_step` — at the ceiling it returns `advanced=False`
          rather than raising, so the conversation continues gracefully;
        * at most one escalation per (session, product), guaranteed by the
          `(session_id, product_id)` unique constraint plus a conditional UPDATE;
        * every call is audited with previous/new step and the trigger context.
        """
        product = await self._products.get_for_store(product_id, store_id)
        if product is None or not product.is_available:
            raise ProductNotFoundException()

        discount = await self._discounts.get_ladder_for_product(store_id, product_id)
        if discount is None or not discount.has_ladder:
            raise DiscountNotFoundException(
                "This product has no negotiable discount configured",
                error_code="NO_DISCOUNT_LADDER",
            )
        max_step = self._effective_max_step(discount)
        existing = await self._steps.get(session_id, product_id)

        if existing is None:
            outcome = await self._create_first_step(
                session_id=session_id,
                product_id=product_id,
                discount=discount,
                max_step=max_step,
            )
        else:
            outcome = await self._advance_existing_step(
                existing=existing, discount=discount, max_step=max_step
            )

        await self._audit.record(
            action=AuditAction.DISCOUNT_STEP_ADVANCED,
            actor_user_id=actor_user_id,
            store_id=store_id,
            entity_type="discount",
            entity_id=discount.id,
            metadata={
                "session_id": str(session_id),
                "product_id": str(product_id),
                "previous_step": outcome["previous_step"],
                "new_step": outcome["current_step"],
                "advanced": outcome["advanced"],
                "trigger": reason[:500],
            },
            ip_address=ip_address,
        )
        await self._session.commit()

        value = self._pricing.ladder_step_value(discount, outcome["current_step"])
        return LadderAdvanceResult(
            discount_id=discount.id,
            product_id=product_id,
            session_id=session_id,
            advanced=outcome["advanced"],
            previous_step=outcome["previous_step"],
            current_step=outcome["current_step"],
            max_step=max_step,
            discount_type=discount.discount_type,
            current_value=value,
            at_ceiling=outcome["current_step"] >= max_step,
            reason=reason[:500],
        )

    async def _create_first_step(
        self,
        *,
        session_id: uuid.UUID,
        product_id: uuid.UUID,
        discount: Discount,
        max_step: int,
    ) -> dict:
        """First escalation: enter the ladder at index 0."""
        try:
            await self._steps.create_first_step(
                session_id=session_id,
                product_id=product_id,
                discount_id=discount.id,
                step_index=0,
            )
        except IntegrityError:
            # A concurrent call won the race; re-read and treat as "already used".
            await self._session.rollback()
            existing = await self._steps.get(session_id, product_id)
            if existing is None:  # pragma: no cover - defensive
                raise
            return {
                "advanced": False,
                "previous_step": existing.current_step,
                "current_step": existing.current_step,
            }
        return {"advanced": True, "previous_step": None, "current_step": 0}

    async def _advance_existing_step(
        self, *, existing: SessionDiscountStep, discount: Discount, max_step: int
    ) -> dict:
        previous = existing.current_step
        advanced = await self._steps.advance_step(
            session_id=existing.session_id,
            product_id=existing.product_id,
            from_step=previous,
            max_step=max_step,
            max_escalations=_MAX_ESCALATIONS_PER_SESSION_PRODUCT,
        )
        if not advanced:
            # Either at the ceiling or the single escalation is already spent.
            return {
                "advanced": False,
                "previous_step": previous,
                "current_step": previous,
            }
        await self._session.refresh(existing)
        return {
            "advanced": True,
            "previous_step": previous,
            "current_step": existing.current_step,
        }

    async def get_session_steps(
        self, session_id: uuid.UUID
    ) -> Sequence[SessionDiscountStep]:
        return await self._steps.list_for_session(session_id)

    # --- usage consumption (Section 12, called inside order creation) -------

    async def consume_for_order(
        self, *, store_id: uuid.UUID, discount_ids: Sequence[uuid.UUID]
    ) -> None:
        """Atomically claim one use of each applied discount.

        Deliberately does NOT commit: it runs inside the order transaction, so a
        later failure rolls the counters back with the order.
        """
        for discount_id in discount_ids:
            claimed = await self._discounts.consume_usage(discount_id, store_id)
            if not claimed:
                raise DiscountExhaustedException(
                    "A discount in this order is no longer available",
                    details={"discount_id": str(discount_id)},
                )

    async def release_for_cancelled_order(
        self, *, store_id: uuid.UUID, discount_ids: Sequence[uuid.UUID]
    ) -> None:
        """Return uses when an order is cancelled. Never drops below zero."""
        for discount_id in discount_ids:
            await self._discounts.release_usage(discount_id, store_id)

    # --- validation ---------------------------------------------------------

    async def _get_owned(self, discount_id: uuid.UUID, store_id: uuid.UUID) -> Discount:
        discount = await self._discounts.get_for_store(discount_id, store_id)
        if discount is None:
            # 404 rather than 403: confirming existence would be an enumeration
            # oracle (ARCHITECTURE.md section 3).
            raise DiscountNotFoundException()
        return discount

    @staticmethod
    def _validate_value(discount_type: DiscountType, value: Decimal) -> None:
        if value is None or value <= _ZERO:
            raise ValidationException(
                "Discount value must be greater than zero",
                error_code="INVALID_DISCOUNT_VALUE",
            )
        if discount_type is DiscountType.PERCENTAGE:
            if value > settings.max_discount_percentage:
                raise ValidationException(
                    "Percentage discount exceeds the platform maximum of "
                    f"{settings.max_discount_percentage}%",
                    error_code="DISCOUNT_PERCENTAGE_TOO_HIGH",
                )

    @staticmethod
    def _validate_ladder(
        discount_type: DiscountType, steps: Sequence[Decimal] | None
    ) -> tuple[list[str] | None, int | None]:
        """Validate and normalise a ladder.

        Steps must be strictly increasing (a ladder that goes down is not a
        negotiation) and every step must respect the platform percentage cap.
        Values are stored as strings in JSONB so no binary-float rounding can
        creep into a money figure.
        """
        if steps is None:
            return None, None
        if len(steps) == 0:
            raise ValidationException(
                "A discount ladder needs at least one step",
                error_code="INVALID_DISCOUNT_LADDER",
            )
        previous: Decimal | None = None
        for step in steps:
            if step is None or step <= _ZERO:
                raise ValidationException(
                    "Ladder steps must be greater than zero",
                    error_code="INVALID_DISCOUNT_LADDER",
                )
            if previous is not None and step <= previous:
                raise ValidationException(
                    "Ladder steps must increase strictly",
                    error_code="INVALID_DISCOUNT_LADDER",
                )
            if (
                discount_type is DiscountType.PERCENTAGE
                and step > settings.max_discount_percentage
            ):
                raise ValidationException(
                    "A ladder step exceeds the platform maximum discount",
                    error_code="DISCOUNT_PERCENTAGE_TOO_HIGH",
                )
            previous = step
        return [str(step) for step in steps], len(steps) - 1

    @staticmethod
    def _effective_max_step(discount: Discount) -> int:
        """Ceiling index, clamped to the actual `steps` length.

        Belt and braces: a misconfigured `max_step` larger than the list must not
        allow indexing past the store's configured values.
        """
        last_index = len(discount.steps or []) - 1
        configured = discount.max_step if discount.max_step is not None else last_index
        return max(0, min(configured, last_index))
