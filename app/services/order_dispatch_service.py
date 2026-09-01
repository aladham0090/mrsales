"""OrderDispatchService — hand a customer's delivery order to the store's
couriers (V1.0.0.5).

`create_for_order` is called from inside `OrderService._create_order_row`,
after the order is flushed, for any order that requested delivery. It creates
one PENDING dispatch (unique on `order_id`, so an idempotent order replay
never double-creates). There is no notification subsystem in V1, so the
store's delivery agents poll `queue`.

A delivery agent claims a PENDING dispatch, then advances it
CLAIMED -> PICKED_UP -> DELIVERED. Only the assignee (or a manager) may
advance it.
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from datetime import datetime, timezone

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.enums import AuditAction, DispatchStatus
from app.core.exceptions import (
    BusinessRuleException,
    ConflictException,
    ForbiddenException,
    NotFoundException,
)
from app.core.permissions import Permission
from app.core.security import AuthContext
from app.models.order import Order
from app.models.order_dispatch import OrderDispatch
from app.repositories.audit_repository import AuditRepository
from app.repositories.order_dispatch_repository import OrderDispatchRepository

# The only status moves a courier endpoint may make.
_ADVANCE_TRANSITIONS: dict[DispatchStatus, frozenset[DispatchStatus]] = {
    DispatchStatus.CLAIMED: frozenset({DispatchStatus.PICKED_UP}),
    DispatchStatus.PICKED_UP: frozenset({DispatchStatus.DELIVERED}),
}
_TIMESTAMP_FIELD = {
    DispatchStatus.PICKED_UP: "picked_up_at",
    DispatchStatus.DELIVERED: "delivered_at",
}


class OrderDispatchNotFoundException(NotFoundException):
    error_code = "ORDER_DISPATCH_NOT_FOUND"
    default_message = "Delivery dispatch was not found"


class OrderDispatchService:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._dispatches = OrderDispatchRepository(session)
        self._audit = AuditRepository(session)

    # --- creation (called from OrderService) --------------------------

    async def create_for_order(
        self,
        order: Order,
        *,
        actor_user_id: uuid.UUID | None,
        ip_address: str | None = None,
    ) -> OrderDispatch | None:
        """Stage a PENDING dispatch for a delivery order. Runs inside the
        order's transaction — no commit here. Returns None if a dispatch for
        this order already exists (idempotent order replay)."""
        existing = await self._dispatches.get_by_order(order.id)
        if existing is not None:
            return None

        dispatch = OrderDispatch(
            order_id=order.id,
            store_id=order.store_id,
            status=DispatchStatus.PENDING,
            shipping_address=order.shipping_address,
        )
        # No commit and no rollback here — this runs inside OrderService's
        # transaction. The pre-check above covers the idempotent-replay case;
        # a genuine concurrent double-create trips the `order_id` unique
        # constraint and the IntegrityError propagates to the caller, whose
        # transaction owner rolls the whole order back.
        self._session.add(dispatch)
        await self._session.flush()

        await self._audit.record(
            action=AuditAction.ORDER_DISPATCH_CREATED,
            actor_user_id=actor_user_id,
            store_id=order.store_id,
            entity_type="order_dispatch",
            entity_id=dispatch.id,
            metadata={"order_id": str(order.id)},
            ip_address=ip_address,
        )
        return dispatch

    # --- courier actions ------------------------------------------------

    async def queue(
        self, auth: AuthContext, *, limit: int = 50, offset: int = 0
    ) -> Sequence[OrderDispatch]:
        store_id = auth.require_store_id()
        return await self._dispatches.queue_for_store(
            store_id, limit=limit, offset=offset
        )

    async def list_mine(
        self,
        auth: AuthContext,
        *,
        limit: int = 50,
        offset: int = 0,
        include_done: bool = False,
    ) -> Sequence[OrderDispatch]:
        store_id = auth.require_store_id()
        return await self._dispatches.assigned_to(
            store_id,
            auth.user_id,
            limit=limit,
            offset=offset,
            include_done=include_done,
        )

    async def get(
        self, auth: AuthContext, dispatch_id: uuid.UUID
    ) -> OrderDispatch:
        store_id = auth.require_store_id()
        dispatch = await self._dispatches.get_for_store_with_order(
            dispatch_id, store_id
        )
        if dispatch is None:
            raise OrderDispatchNotFoundException()
        return dispatch

    async def claim(
        self,
        auth: AuthContext,
        dispatch_id: uuid.UUID,
        *,
        ip_address: str | None = None,
    ) -> OrderDispatch:
        store_id = auth.require_store_id()
        # Make sure it exists / belongs to the store before the conditional
        # update, so a bad id is a 404 not a silent no-op.
        dispatch = await self._dispatches.get_for_store_with_order(
            dispatch_id, store_id
        )
        if dispatch is None:
            raise OrderDispatchNotFoundException()

        claimed = await self._dispatches.claim(
            dispatch_id, store_id, auth.user_id
        )
        if claimed == 0:
            raise ConflictException(
                "This delivery has already been claimed",
                error_code="DISPATCH_ALREADY_CLAIMED",
            )

        await self._audit.record(
            action=AuditAction.ORDER_DISPATCH_CLAIMED,
            actor_user_id=auth.user_id,
            store_id=store_id,
            entity_type="order_dispatch",
            entity_id=dispatch_id,
            metadata={"order_id": str(dispatch.order_id)},
            ip_address=ip_address,
        )
        await self._session.commit()
        return await self.get(auth, dispatch_id)

    async def advance(
        self,
        auth: AuthContext,
        dispatch_id: uuid.UUID,
        to_status: DispatchStatus,
        *,
        ip_address: str | None = None,
    ) -> OrderDispatch:
        store_id = auth.require_store_id()
        dispatch = await self._dispatches.get_for_store_with_order(
            dispatch_id, store_id
        )
        if dispatch is None:
            raise OrderDispatchNotFoundException()

        # Transition validity first: a PENDING (unclaimed) dispatch is not
        # advanceable at all, and "claim it first" is a clearer answer than
        # "you're not the assignee" for a row nobody has taken yet.
        allowed = _ADVANCE_TRANSITIONS.get(dispatch.status, frozenset())
        if to_status not in allowed:
            raise BusinessRuleException(
                "That delivery status change is not allowed",
                error_code="DISPATCH_INVALID_TRANSITION",
                details={
                    "from": dispatch.status.value,
                    "to": to_status.value,
                },
            )

        is_manager = auth.has_permission(Permission.REPORT_READ)
        if dispatch.assigned_user_id != auth.user_id and not is_manager:
            raise ForbiddenException(
                "Only the assigned delivery agent can update this delivery",
                error_code="DISPATCH_NOT_ASSIGNEE",
            )

        dispatch.status = to_status
        setattr(
            dispatch,
            _TIMESTAMP_FIELD[to_status],
            datetime.now(timezone.utc),
        )
        await self._session.flush()

        await self._audit.record(
            action=AuditAction.ORDER_DISPATCH_STATUS_CHANGED,
            actor_user_id=auth.user_id,
            store_id=store_id,
            entity_type="order_dispatch",
            entity_id=dispatch_id,
            metadata={
                "order_id": str(dispatch.order_id),
                "status": to_status.value,
            },
            ip_address=ip_address,
        )
        await self._session.commit()
        return await self.get(auth, dispatch_id)
