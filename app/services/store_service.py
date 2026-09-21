"""StoreService — Sections 7, 8, 48.

Store deactivation is the delicate part: it must stop new orders and hide
inventory without destroying anything (Section 48), and it must be audited.
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from datetime import datetime, timezone

from sqlalchemy import update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.enums import AuditAction, ChatSessionStatus, Role, StoreStatus
from app.core.exceptions import (
    BusinessRuleException,
    ConflictException,
    ForbiddenException,
    NotFoundException,
    StoreNotFoundException,
    ValidationException,
)
from app.core.security import AuthContext
from app.models.chat_session import ChatSession
from app.models.store import Store
from app.models.store_user import StoreUser
from app.repositories.audit_repository import AuditRepository
from app.repositories.product_repository import ProductRepository
from app.repositories.store_repository import StoreRepository, StoreUserRepository
from app.repositories.user_repository import UserRepository
from app.schemas.store import (
    StoreUpdateRequest,
    StoreUserInviteRequest,
    StoreUserRoleChangeRequest,
)

# Roles that make sense inside a store. CUSTOMER is a separate identity
# (Section 6) and PLATFORM_ADMIN is granted by the platform, not by a store.
# STORE_DELIVERY_AGENT (V1.0.0.5) is a store-assignable courier login.
# STORE_CASHIER (Items/Batches/Combos round) is a named till-facing tier,
# same permission set as STORE_EMPLOYEE today (see app/core/permissions.py).
_ASSIGNABLE_STORE_ROLES = frozenset(
    {
        Role.STORE_OWNER,
        Role.STORE_MANAGER,
        Role.STORE_EMPLOYEE,
        Role.STORE_CASHIER,
        Role.STORE_DELIVERY_AGENT,
    }
)


class StoreUserNotFoundException(NotFoundException):
    error_code = "STORE_USER_NOT_FOUND"
    default_message = "Store user was not found"


class StoreService:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._stores = StoreRepository(session)
        self._store_users = StoreUserRepository(session)
        self._users = UserRepository(session)
        self._products = ProductRepository(session)
        self._audit = AuditRepository(session)

    # --- profile ------------------------------------------------------------

    async def get_own_store(self, auth: AuthContext) -> Store:
        store = await self._stores.get(auth.require_store_id())
        if store is None:  # pragma: no cover - token would be stale
            raise StoreNotFoundException()
        return store

    async def get_by_id(self, store_id: uuid.UUID) -> Store:
        """Plain lookup by id, no ownership check — for internal callers
        (e.g. OrderService's cancellation-window check) that already know
        which store an order belongs to and just need its settings."""
        store = await self._stores.get(store_id)
        if store is None:
            raise StoreNotFoundException()
        return store

    async def update_own_store(
        self,
        auth: AuthContext,
        payload: StoreUpdateRequest,
        *,
        ip_address: str | None = None,
    ) -> Store:
        store = await self.get_own_store(auth)
        values = payload.model_dump(exclude_unset=True)
        if not values:
            raise ValidationException("No fields to update", error_code="EMPTY_UPDATE")
        # `status`, `is_active` and `is_verified` are absent from the request
        # schema on purpose: a store cannot promote itself (Section 7).
        await self._stores.update_fields(store, values)
        await self._audit.record(
            action=AuditAction.STORE_PROFILE_UPDATED,
            actor_user_id=auth.user_id,
            store_id=store.id,
            entity_type="store",
            entity_id=store.id,
            metadata={"fields": sorted(values.keys())},
            ip_address=ip_address,
        )
        await self._session.commit()
        return store

    async def get_public(self, store_id: uuid.UUID) -> Store:
        store = await self._stores.get_active(store_id)
        if store is None:
            raise StoreNotFoundException()
        return store

    async def list_public(
        self,
        *,
        limit: int = 50,
        offset: int = 0,
        business_category: str | None = None,
    ) -> Sequence[Store]:
        return await self._stores.list_public(
            limit=limit, offset=offset, business_category=business_category
        )

    # --- deactivation / status (Section 48) ---------------------------------

    async def deactivate_own_store(
        self,
        auth: AuthContext,
        *,
        reason: str | None = None,
        ip_address: str | None = None,
    ) -> Store:
        """Owner-initiated deactivation. Soft, reversible, fully audited."""
        store = await self.get_own_store(auth)
        return await self._apply_status(
            store,
            StoreStatus.DEACTIVATED,
            actor_user_id=auth.user_id,
            reason=reason,
            ip_address=ip_address,
        )

    async def set_status_as_platform_admin(
        self,
        auth: AuthContext,
        store_id: uuid.UUID,
        status: StoreStatus,
        *,
        reason: str | None = None,
        ip_address: str | None = None,
    ) -> Store:
        """Platform-level store action (Section 7): admin only."""
        if not auth.is_platform_admin:
            raise ForbiddenException(
                "Platform administrator access is required",
                error_code="PLATFORM_ADMIN_REQUIRED",
            )
        store = await self._stores.get(store_id)
        if store is None:
            raise StoreNotFoundException()
        return await self._apply_status(
            store,
            status,
            actor_user_id=auth.user_id,
            reason=reason,
            ip_address=ip_address,
        )

    async def _apply_status(
        self,
        store: Store,
        status: StoreStatus,
        *,
        actor_user_id: uuid.UUID,
        reason: str | None,
        ip_address: str | None,
    ) -> Store:
        """Single transaction: status + cascade + audit (Section 32 / 48)."""
        previous = store.status
        now = datetime.now(timezone.utc)
        store.status = status
        store.is_active = status is StoreStatus.ACTIVE
        deactivating = status in {StoreStatus.DEACTIVATED, StoreStatus.SUSPENDED}
        store.deactivated_at = now if deactivating else None

        products_hidden = 0
        sessions_released = 0
        if deactivating:
            # Products stop being active sales inventory. Soft only: nothing is
            # deleted and reactivating the store can restore them.
            products_hidden = await self._products.deactivate_all_for_store(store.id)
            sessions_released = await self._release_sessions(store.id)

        await self._audit.record(
            action=AuditAction.STORE_STATUS_CHANGED,
            actor_user_id=actor_user_id,
            store_id=store.id,
            entity_type="store",
            entity_id=store.id,
            metadata={
                "previous_status": previous.value,
                "new_status": status.value,
                "products_deactivated": products_hidden,
                "sessions_released": sessions_released,
                "reason": (reason or "")[:500] or None,
            },
            ip_address=ip_address,
        )
        await self._session.commit()
        return store

    async def _release_sessions(self, store_id: uuid.UUID) -> int:
        """Detach active chat sessions from a store that can no longer sell.

        The session survives (the customer keeps their history) but no longer
        points at a store that cannot transact.
        """
        result = await self._session.execute(
            update(ChatSession)
            .where(
                ChatSession.selected_store_id == store_id,
                ChatSession.status == ChatSessionStatus.ACTIVE,
            )
            .values(selected_store_id=None)
        )
        return result.rowcount or 0

    async def assert_can_accept_orders(self, store_id: uuid.UUID) -> Store:
        """Gate used by OrderService (Section 48)."""
        store = await self._stores.get(store_id)
        if store is None:
            raise StoreNotFoundException()
        if not store.can_transact:
            raise BusinessRuleException(
                "This store is not currently accepting orders",
                error_code="STORE_INACTIVE",
            )
        return store

    # --- store users (Section 8) -------------------------------------------

    async def list_store_users(
        self, auth: AuthContext, *, limit: int = 50, offset: int = 0
    ) -> Sequence[StoreUser]:
        return await self._store_users.list_for_store(
            auth.require_store_id(), limit=limit, offset=offset
        )

    async def add_store_user(
        self,
        auth: AuthContext,
        payload: StoreUserInviteRequest,
        *,
        ip_address: str | None = None,
    ) -> StoreUser:
        store_id = auth.require_store_id()
        self._validate_assignable_role(payload.role)
        user = await self._users.get_by_email(payload.email)
        if user is None:
            # No account creation here: the person registers themselves, so no
            # store can mint credentials for someone else.
            raise NotFoundException(
                "No platform account exists for that email address",
                error_code="USER_NOT_FOUND",
            )
        membership = StoreUser(
            store_id=store_id, user_id=user.id, role=payload.role, is_active=True
        )
        membership.user = user
        try:
            await self._store_users.add_and_flush(membership)
        except IntegrityError as exc:
            await self._session.rollback()
            raise ConflictException(
                "That user is already a member of this store",
                error_code="STORE_USER_EXISTS",
            ) from exc

        await self._audit.record(
            action=AuditAction.USER_PERMISSION_CHANGED,
            actor_user_id=auth.user_id,
            store_id=store_id,
            entity_type="store_user",
            entity_id=membership.id,
            metadata={"added_role": payload.role.value},
            ip_address=ip_address,
        )
        await self._session.commit()
        return membership

    async def change_store_user_role(
        self,
        auth: AuthContext,
        store_user_id: uuid.UUID,
        payload: StoreUserRoleChangeRequest,
        *,
        ip_address: str | None = None,
    ) -> StoreUser:
        store_id = auth.require_store_id()
        self._validate_assignable_role(payload.role)
        membership = await self._store_users.get_for_store(store_user_id, store_id)
        if membership is None:
            raise StoreUserNotFoundException()

        previous = membership.role
        if (
            previous is Role.STORE_OWNER
            and payload.role is not Role.STORE_OWNER
            and await self._store_users.count_owners(store_id) <= 1
        ):
            # A store must never be left without an owner.
            raise BusinessRuleException(
                "A store must keep at least one active owner",
                error_code="LAST_OWNER_PROTECTED",
            )

        membership.role = payload.role
        await self._session.flush()
        await self._audit.record(
            action=AuditAction.USER_PERMISSION_CHANGED,
            actor_user_id=auth.user_id,
            store_id=store_id,
            entity_type="store_user",
            entity_id=membership.id,
            metadata={"previous_role": previous.value, "new_role": payload.role.value},
            ip_address=ip_address,
        )
        await self._session.commit()
        return membership

    async def deactivate_store_user(
        self,
        auth: AuthContext,
        store_user_id: uuid.UUID,
        *,
        ip_address: str | None = None,
    ) -> StoreUser:
        store_id = auth.require_store_id()
        membership = await self._store_users.get_for_store(store_user_id, store_id)
        if membership is None:
            raise StoreUserNotFoundException()
        if (
            membership.role is Role.STORE_OWNER
            and await self._store_users.count_owners(store_id) <= 1
        ):
            raise BusinessRuleException(
                "A store must keep at least one active owner",
                error_code="LAST_OWNER_PROTECTED",
            )
        membership.is_active = False
        await self._session.flush()
        await self._audit.record(
            action=AuditAction.USER_PERMISSION_CHANGED,
            actor_user_id=auth.user_id,
            store_id=store_id,
            entity_type="store_user",
            entity_id=membership.id,
            metadata={"deactivated_role": membership.role.value},
            ip_address=ip_address,
        )
        await self._session.commit()
        return membership

    @staticmethod
    def _validate_assignable_role(role: Role) -> None:
        if role not in _ASSIGNABLE_STORE_ROLES:
            raise ValidationException(
                "That role cannot be assigned within a store",
                error_code="ROLE_NOT_ASSIGNABLE",
                details={"assignable": sorted(r.value for r in _ASSIGNABLE_STORE_ROLES)},
            )
