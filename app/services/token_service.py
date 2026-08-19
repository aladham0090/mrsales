"""Token revocation (Section 28: "logout/revocation strategy").

JWTs are stateless, so revocation needs a deny-list. We store only the token's
`jti` (never the token itself) with a TTL matching the token's remaining life, so
the list self-prunes and holds nothing sensitive.
"""

from __future__ import annotations

from datetime import datetime, timezone

from app.core.enums import TokenType
from app.core.redis_client import CounterStore
from app.core.security import decode_token

_REVOKED_PREFIX = "auth:revoked:jti:"
_USER_EPOCH_PREFIX = "auth:epoch:user:"


class TokenRevocationService:
    """Deny-list for access/refresh tokens."""

    def __init__(self, store: CounterStore | None = None) -> None:
        self._store = store or CounterStore()

    async def revoke(self, token_id: str, *, expires_at_epoch: int) -> None:
        if not token_id:
            return
        remaining = expires_at_epoch - int(datetime.now(timezone.utc).timestamp())
        if remaining <= 0:
            return  # already expired: nothing to deny
        await self._store.set_flag(f"{_REVOKED_PREFIX}{token_id}", remaining)

    async def revoke_token(self, token: str, *, token_type: TokenType) -> None:
        """Decode-then-revoke. An invalid token raises, so callers can 401."""
        payload = decode_token(token, expected_type=token_type)
        await self.revoke(
            str(payload.get("jti", "")), expires_at_epoch=int(payload["exp"])
        )

    async def is_revoked(self, token_id: str) -> bool:
        if not token_id:
            return False
        return await self._store.has_flag(f"{_REVOKED_PREFIX}{token_id}")
