"""Login brute-force protection (Section 28 / 30).

Two independent fixed windows are counted: by email and by client IP, so
neither a password-spray across accounts nor a single-account attack goes
unthrottled. Counters are keyed by a hash of the identifier so Redis never
holds a plaintext email address.
"""

from __future__ import annotations

import hashlib

from app.core.config import settings
from app.core.exceptions import RateLimitException
from app.core.redis_client import CounterStore

_EMAIL_PREFIX = "auth:login:fail:email:"
_IP_PREFIX = "auth:login:fail:ip:"


def _fingerprint(value: str) -> str:
    return hashlib.sha256(value.strip().lower().encode("utf-8")).hexdigest()[:32]


class LoginThrottle:
    """Counts failed logins and blocks once the threshold is crossed."""

    def __init__(self, store: CounterStore | None = None) -> None:
        self._store = store or CounterStore()

    @property
    def _window(self) -> int:
        return settings.login_rate_limit_window_seconds

    @property
    def _max_attempts(self) -> int:
        return settings.login_rate_limit_max_attempts

    def _keys(self, email: str, ip_address: str | None) -> list[str]:
        keys = [f"{_EMAIL_PREFIX}{_fingerprint(email)}"]
        if ip_address:
            keys.append(f"{_IP_PREFIX}{_fingerprint(ip_address)}")
        return keys

    async def assert_allowed(self, email: str, ip_address: str | None = None) -> None:
        """Raise before any password verification happens."""
        for key in self._keys(email, ip_address):
            if await self._store.get_count(key) >= self._max_attempts:
                retry_after = await self._store.ttl(key) or self._window
                raise RateLimitException(
                    "Too many failed sign-in attempts. Please try again later.",
                    error_code="LOGIN_RATE_LIMITED",
                    details={"retry_after_seconds": retry_after},
                )

    async def record_failure(self, email: str, ip_address: str | None = None) -> None:
        for key in self._keys(email, ip_address):
            await self._store.increment(key, self._window)

    async def clear(self, email: str, ip_address: str | None = None) -> None:
        """Called on a successful login so a legitimate user is not penalised."""
        for key in self._keys(email, ip_address):
            await self._store.reset(key)
