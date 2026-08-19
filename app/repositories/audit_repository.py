"""Audit log data access — Section 18.

Append-only: there is deliberately no update or delete method here.
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from typing import Any

from sqlalchemy import select

from app.core.enums import AuditAction
from app.models.audit_log import AuditLog
from app.repositories.base import BaseRepository


class AuditRepository(BaseRepository[AuditLog]):
    model = AuditLog

    async def record(
        self,
        *,
        action: AuditAction,
        actor_user_id: uuid.UUID | None = None,
        store_id: uuid.UUID | None = None,
        entity_type: str | None = None,
        entity_id: uuid.UUID | None = None,
        metadata: dict[str, Any] | None = None,
        ip_address: str | None = None,
    ) -> AuditLog:
        """Stage an audit row inside the caller's transaction.

        Metadata must never carry secrets (Section 30) — callers pass only
        identifiers and business facts.
        """
        entry = AuditLog(
            action=action,
            actor_user_id=actor_user_id,
            store_id=store_id,
            entity_type=entity_type,
            entity_id=entity_id,
            meta=metadata,
            ip_address=ip_address,
        )
        self._session.add(entry)
        return entry

    async def list_for_store(
        self, store_id: uuid.UUID, *, limit: int = 50, offset: int = 0
    ) -> Sequence[AuditLog]:
        stmt = (
            select(AuditLog)
            .where(AuditLog.store_id == store_id)
            .order_by(AuditLog.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        return await self._all(stmt)

    async def list_by_action(
        self, action: AuditAction, *, limit: int = 50
    ) -> Sequence[AuditLog]:
        stmt = (
            select(AuditLog)
            .where(AuditLog.action == action)
            .order_by(AuditLog.created_at.desc())
            .limit(limit)
        )
        return await self._all(stmt)

    async def list_for_entity(
        self, entity_type: str, entity_id: uuid.UUID, *, limit: int = 50
    ) -> Sequence[AuditLog]:
        stmt = (
            select(AuditLog)
            .where(AuditLog.entity_type == entity_type, AuditLog.entity_id == entity_id)
            .order_by(AuditLog.created_at.desc())
            .limit(limit)
        )
        return await self._all(stmt)
