"""Admin dashboard round: login for the single hardcoded super-admin.

No signup, no password reset, no admin_users table - `settings.admin_email`
/ `settings.admin_password_hash` are the entire account. Verified against
the same `verify_password`/`LoginThrottle` machinery as customer/store
login so this endpoint gets identical brute-force protection despite having
no backing DB row.
"""

from __future__ import annotations

from app.core.config import settings
from app.core.exceptions import UnauthorizedException
from app.core.security import (
    create_admin_access_token,
    hash_for_timing_equalisation,
    verify_password,
)
from app.repositories.audit_repository import AuditRepository
from app.core.enums import AuditAction
from app.schemas.admin import AdminTokenResponse
from app.services.login_throttle import LoginThrottle
from sqlalchemy.ext.asyncio import AsyncSession

_INVALID_CREDENTIALS = "Email or password is incorrect"


class AdminAuthService:
    def __init__(
        self, session: AsyncSession, *, throttle: LoginThrottle | None = None
    ) -> None:
        self._session = session
        self._audit = AuditRepository(session)
        self._throttle = throttle or LoginThrottle()

    async def login(
        self, email: str, password: str, *, ip_address: str | None = None
    ) -> AdminTokenResponse:
        await self._throttle.assert_allowed(email, ip_address)

        if email.strip().lower() != settings.admin_email.strip().lower():
            # Same wall-clock cost as a real password check, so an unknown
            # email is not distinguishable by timing from a wrong password.
            hash_for_timing_equalisation(password)
            await self._throttle.record_failure(email, ip_address)
            await self._audit.record(
                action=AuditAction.LOGIN_FAILED,
                ip_address=ip_address,
                metadata={"context": "admin", "reason": "unknown_email"},
            )
            await self._session.commit()
            raise UnauthorizedException(
                _INVALID_CREDENTIALS, error_code="INVALID_CREDENTIALS"
            )

        if not verify_password(password, settings.admin_password_hash):
            await self._throttle.record_failure(email, ip_address)
            await self._audit.record(
                action=AuditAction.LOGIN_FAILED,
                ip_address=ip_address,
                metadata={"context": "admin", "reason": "bad_password"},
            )
            await self._session.commit()
            raise UnauthorizedException(
                _INVALID_CREDENTIALS, error_code="INVALID_CREDENTIALS"
            )

        await self._throttle.clear(email, ip_address)
        await self._audit.record(
            action=AuditAction.LOGIN,
            ip_address=ip_address,
            metadata={"context": "admin"},
        )
        await self._session.commit()

        return AdminTokenResponse(
            access_token=create_admin_access_token(),
            expires_in_seconds=settings.jwt_access_token_expire_minutes * 60,
        )
