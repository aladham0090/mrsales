"""Password hashing and JWT issuance/verification (Section 28).

Identity separation (Section 6) is structural here: a token always carries
exactly one `ctx`, and `AuthContext` cannot represent both contexts at once.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any

import jwt
from passlib.context import CryptContext

from app.core.config import settings
from app.core.enums import AuthContextType, Role, TokenType
from app.core.exceptions import UnauthorizedException, ValidationException
from app.core.permissions import Permission, permissions_for

_pwd_context = CryptContext(
    schemes=["bcrypt"],
    deprecated="auto",
    bcrypt__rounds=settings.bcrypt_rounds,
)

# bcrypt silently truncates beyond 72 bytes; reject rather than mislead.
_MAX_PASSWORD_BYTES = 72
_MIN_PASSWORD_LENGTH = 8


def hash_password(plain_password: str) -> str:
    validate_password_strength(plain_password)
    return _pwd_context.hash(plain_password)


def verify_password(plain_password: str, password_hash: str) -> bool:
    if not password_hash:
        return False
    try:
        return _pwd_context.verify(plain_password, password_hash)
    except ValueError:
        # Malformed/legacy hash: treat as a failed login, never a 500.
        return False


def hash_for_timing_equalisation(password: str) -> None:
    """Burn a hash round for an unknown account.

    Without this, "unknown email" returns measurably faster than "wrong
    password", which leaks account existence even though the response bodies are
    identical. The result is deliberately discarded.
    """
    try:
        _pwd_context.hash(password[:_MAX_PASSWORD_BYTES])
    except (ValueError, TypeError):  # pragma: no cover - never a login failure
        pass


def validate_password_strength(password: str) -> None:
    """Section 28: secure password validation."""
    if len(password) < _MIN_PASSWORD_LENGTH:
        raise ValidationException(
            f"Password must be at least {_MIN_PASSWORD_LENGTH} characters long",
            error_code="WEAK_PASSWORD",
        )
    if len(password.encode("utf-8")) > _MAX_PASSWORD_BYTES:
        raise ValidationException(
            "Password is too long (maximum 72 bytes)", error_code="WEAK_PASSWORD"
        )
    if password.lower() == password or password.upper() == password:
        raise ValidationException(
            "Password must contain both uppercase and lowercase characters",
            error_code="WEAK_PASSWORD",
        )
    if not any(char.isdigit() for char in password):
        raise ValidationException(
            "Password must contain at least one digit", error_code="WEAK_PASSWORD"
        )


@dataclass(frozen=True, slots=True)
class AuthContext:
    """The authenticated caller. Exactly one context type, per Section 6."""

    user_id: uuid.UUID
    context_type: AuthContextType
    role: Role
    token_id: str
    customer_id: uuid.UUID | None = None
    store_id: uuid.UUID | None = None
    store_user_id: uuid.UUID | None = None
    is_verified: bool = False
    permissions: frozenset[Permission] = field(default_factory=frozenset)

    @property
    def is_customer(self) -> bool:
        return self.context_type is AuthContextType.CUSTOMER

    @property
    def is_store_user(self) -> bool:
        return self.context_type is AuthContextType.STORE_USER

    @property
    def is_platform_admin(self) -> bool:
        """A store_user whose role is PLATFORM_ADMIN (Section 7) — e.g. for
        `POST /stores/{id}/status`. Distinct from `is_admin_context`, which
        is the separate hardcoded super-admin identity from the admin
        dashboard round; the two concepts happen to share the word "admin"
        but are not the same mechanism and are not interchangeable."""
        return self.role is Role.PLATFORM_ADMIN

    @property
    def is_admin_context(self) -> bool:
        """The single hardcoded platform-operator identity (admin dashboard
        round) — settings.admin_email, no store_id/customer_id, never a
        `store_users` row. See `is_platform_admin` for the pre-existing,
        different Section-7 concept this is not to be confused with."""
        return self.context_type is AuthContextType.PLATFORM_ADMIN

    def has_permission(self, permission: Permission) -> bool:
        return permission in self.permissions

    def require_customer_id(self) -> uuid.UUID:
        if not self.is_customer or self.customer_id is None:
            raise UnauthorizedException("A customer context is required")
        return self.customer_id

    def require_store_id(self) -> uuid.UUID:
        if not self.is_store_user or self.store_id is None:
            raise UnauthorizedException("A store-user context is required")
        return self.store_id

    def require_store_context(self) -> tuple[uuid.UUID, uuid.UUID]:
        """The store-side counterpart of `require_customer_id()`.

        Returns `(store_id, store_user_id)` together, for owner-side flows
        (owner chat) that must attribute a row to both the tenant and the
        individual staff member acting.
        """
        store_id = self.require_store_id()
        if self.store_user_id is None:
            raise UnauthorizedException("A store-user context is required")
        return store_id, self.store_user_id


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _encode(payload: dict[str, Any]) -> str:
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def create_access_token(
    *,
    user_id: uuid.UUID,
    context_type: AuthContextType,
    role: Role,
    customer_id: uuid.UUID | None = None,
    store_id: uuid.UUID | None = None,
    store_user_id: uuid.UUID | None = None,
    is_verified: bool = False,
) -> str:
    _assert_context_consistent(context_type, customer_id, store_id)
    issued_at = _now()
    payload: dict[str, Any] = {
        "sub": str(user_id),
        "ctx": context_type.value,
        "role": role.value,
        "typ": TokenType.ACCESS.value,
        "vfd": is_verified,
        "jti": uuid.uuid4().hex,
        "iat": int(issued_at.timestamp()),
        "exp": int(
            (
                issued_at + timedelta(minutes=settings.jwt_access_token_expire_minutes)
            ).timestamp()
        ),
    }
    if customer_id is not None:
        payload["cid"] = str(customer_id)
    if store_id is not None:
        payload["sid"] = str(store_id)
    if store_user_id is not None:
        payload["suid"] = str(store_user_id)
    return _encode(payload)


def create_admin_access_token() -> str:
    """The single hardcoded platform-admin identity's token.

    No refresh token: one operator re-authenticating occasionally does not
    justify building refresh-rotation for a one-account system. `sub` is a
    fixed nil UUID rather than a real users.id — there is no admin row in
    the database (Section: admin dashboard round)."""
    issued_at = _now()
    payload: dict[str, Any] = {
        "sub": str(uuid.UUID(int=0)),
        "ctx": AuthContextType.PLATFORM_ADMIN.value,
        "role": Role.PLATFORM_ADMIN.value,
        "typ": TokenType.ACCESS.value,
        "vfd": True,
        "jti": uuid.uuid4().hex,
        "iat": int(issued_at.timestamp()),
        "exp": int(
            (
                issued_at + timedelta(minutes=settings.jwt_access_token_expire_minutes)
            ).timestamp()
        ),
    }
    return _encode(payload)


def create_refresh_token(
    *,
    user_id: uuid.UUID,
    context_type: AuthContextType,
    role: Role,
    customer_id: uuid.UUID | None = None,
    store_id: uuid.UUID | None = None,
    store_user_id: uuid.UUID | None = None,
) -> str:
    """Refresh tokens carry the same ctx: refreshing can never switch context."""
    _assert_context_consistent(context_type, customer_id, store_id)
    issued_at = _now()
    payload: dict[str, Any] = {
        "sub": str(user_id),
        "ctx": context_type.value,
        "role": role.value,
        "typ": TokenType.REFRESH.value,
        "jti": uuid.uuid4().hex,
        "iat": int(issued_at.timestamp()),
        "exp": int(
            (
                issued_at + timedelta(days=settings.jwt_refresh_token_expire_days)
            ).timestamp()
        ),
    }
    if customer_id is not None:
        payload["cid"] = str(customer_id)
    if store_id is not None:
        payload["sid"] = str(store_id)
    if store_user_id is not None:
        payload["suid"] = str(store_user_id)
    return _encode(payload)


def _assert_context_consistent(
    context_type: AuthContextType,
    customer_id: uuid.UUID | None,
    store_id: uuid.UUID | None,
) -> None:
    """A token must never be mintable with both identities attached."""
    if context_type is AuthContextType.CUSTOMER:
        if customer_id is None:
            raise ValueError("customer context requires customer_id")
        if store_id is not None:
            raise ValueError("customer context must not carry store_id")
    else:
        if store_id is None:
            raise ValueError("store_user context requires store_id")
        if customer_id is not None:
            raise ValueError("store_user context must not carry customer_id")


def decode_token(token: str, *, expected_type: TokenType) -> dict[str, Any]:
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret,
            algorithms=[settings.jwt_algorithm],
            options={"require": ["exp", "sub", "jti"]},
        )
    except jwt.ExpiredSignatureError as exc:
        raise UnauthorizedException(
            "Token has expired", error_code="TOKEN_EXPIRED"
        ) from exc
    except jwt.InvalidTokenError as exc:
        raise UnauthorizedException(
            "Token is invalid", error_code="TOKEN_INVALID"
        ) from exc

    if payload.get("typ") != expected_type.value:
        raise UnauthorizedException(
            "Wrong token type for this operation", error_code="TOKEN_INVALID"
        )
    return payload


def auth_context_from_token(token: str) -> AuthContext:
    payload = decode_token(token, expected_type=TokenType.ACCESS)
    return _context_from_payload(payload)


def _context_from_payload(payload: dict[str, Any]) -> AuthContext:
    try:
        context_type = AuthContextType(payload["ctx"])
        role = Role(payload["role"])
        user_id = uuid.UUID(payload["sub"])
    except (KeyError, ValueError) as exc:
        raise UnauthorizedException(
            "Token is invalid", error_code="TOKEN_INVALID"
        ) from exc

    customer_id = _optional_uuid(payload.get("cid"))
    store_id = _optional_uuid(payload.get("sid"))

    # Defense in depth: reject a token that somehow carries both identities.
    if customer_id is not None and store_id is not None:
        raise UnauthorizedException(
            "Token mixes customer and store contexts", error_code="TOKEN_INVALID"
        )
    if context_type is AuthContextType.CUSTOMER and customer_id is None:
        raise UnauthorizedException(
            "Token is invalid", error_code="TOKEN_INVALID"
        )
    if context_type is AuthContextType.STORE_USER and store_id is None:
        raise UnauthorizedException(
            "Token is invalid", error_code="TOKEN_INVALID"
        )

    return AuthContext(
        user_id=user_id,
        context_type=context_type,
        role=role,
        token_id=str(payload.get("jti", "")),
        customer_id=customer_id,
        store_id=store_id,
        store_user_id=_optional_uuid(payload.get("suid")),
        is_verified=bool(payload.get("vfd", False)),
        permissions=permissions_for(role)
        if context_type is AuthContextType.STORE_USER
        else frozenset(),
    )


def _optional_uuid(raw: Any) -> uuid.UUID | None:
    if raw is None:
        return None
    try:
        return uuid.UUID(str(raw))
    except ValueError as exc:
        raise UnauthorizedException(
            "Token is invalid", error_code="TOKEN_INVALID"
        ) from exc
