"""Customer profile data access — Section 6.

Customers are global to the platform, not store-owned, so this is a plain
`BaseRepository`. Cross-customer protection is enforced by matching the
authenticated `customer_id`, done in the service layer.
"""

from __future__ import annotations

import uuid

from sqlalchemy import select

from app.models.customer import Customer
from app.repositories.base import BaseRepository


class CustomerRepository(BaseRepository[Customer]):
    model = Customer

    async def get_by_user_id(self, user_id: uuid.UUID) -> Customer | None:
        stmt = select(Customer).where(Customer.user_id == user_id)
        return await self._first(stmt)

    async def get_active(self, customer_id: uuid.UUID) -> Customer | None:
        stmt = select(Customer).where(
            Customer.id == customer_id, Customer.is_active.is_(True)
        )
        return await self._first(stmt)

    async def get_by_connector_identity(
        self, connector_identity: str
    ) -> Customer | None:
        """Finds the shadow customer for a WhatsApp/Telegram sender, e.g.
        "whatsapp:+201234567" or "telegram:987654321" (connector round)."""
        stmt = select(Customer).where(
            Customer.connector_identity == connector_identity
        )
        return await self._first(stmt)
