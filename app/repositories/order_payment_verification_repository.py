"""OrderPaymentVerification data access (payment-photo-verification round)."""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from typing import Any

from sqlalchemy import select

from app.models.order_payment_verification import OrderPaymentVerification
from app.repositories.base import BaseRepository


class OrderPaymentVerificationRepository(BaseRepository[OrderPaymentVerification]):
    model = OrderPaymentVerification

    async def resolve_fields(
        self, entity: OrderPaymentVerification, values: dict[str, Any]
    ) -> OrderPaymentVerification:
        """Same "apply a validated field map" shape as
        `BaseRepository.update_fields`, without assuming `TimestampMixin`'s
        `updated_at` — this model has no such column by design (it is an
        append-only attempt log, not a row with its own edit history)."""
        for field, value in values.items():
            setattr(entity, field, value)
        await self._session.flush()
        return entity

    async def list_for_order(
        self, order_id: uuid.UUID
    ) -> Sequence[OrderPaymentVerification]:
        stmt = (
            select(OrderPaymentVerification)
            .where(OrderPaymentVerification.order_id == order_id)
            .order_by(OrderPaymentVerification.created_at.desc())
        )
        return await self._all(stmt)

    async def latest_for_order(
        self, order_id: uuid.UUID
    ) -> OrderPaymentVerification | None:
        stmt = (
            select(OrderPaymentVerification)
            .where(OrderPaymentVerification.order_id == order_id)
            .order_by(OrderPaymentVerification.created_at.desc())
            .limit(1)
        )
        return await self._first(stmt)
