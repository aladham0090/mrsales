"""User (authentication identity) data access — Section 5."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import select, update
from sqlalchemy.orm import selectinload

from app.models.user import User
from app.repositories.base import BaseRepository


class UserRepository(BaseRepository[User]):
    model = User

    async def get_by_email(self, email: str) -> User | None:
        """Emails are stored lowercased; normalise before comparing."""
        stmt = select(User).where(User.email == email.strip().lower())
        return await self._first(stmt)

    async def get_by_email_with_identities(self, email: str) -> User | None:
        stmt = (
            select(User)
            .where(User.email == email.strip().lower())
            .options(
                selectinload(User.customer),
                selectinload(User.store_users),
            )
        )
        return await self._first(stmt)

    async def get_by_phone(self, phone: str) -> User | None:
        stmt = select(User).where(User.phone == phone.strip())
        return await self._first(stmt)

    async def email_exists(self, email: str) -> bool:
        return await self.get_by_email(email) is not None

    async def phone_exists(self, phone: str) -> bool:
        return await self.get_by_phone(phone) is not None

    async def touch_last_login(self, user_id: uuid.UUID, when: datetime) -> None:
        await self._session.execute(
            update(User).where(User.id == user_id).values(last_login_at=when)
        )
