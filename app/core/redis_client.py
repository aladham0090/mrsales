"""Redis access with a bounded in-process fallback.

Redis is where cross-instance state lives (Section 41/42): login throttles,
token revocation, AI rate limits. If Redis is unreachable we must not fail open
on security controls, so the fallback is a real (if single-process) counter store
rather than a no-op. `is_distributed` tells callers whether limits hold across
instances, which matters for the Section 42 requirement.
"""

from __future__ import annotations

import asyncio
import time

from redis.asyncio import Redis
from redis.exceptions import RedisError

from app.core.config import settings

_client: Redis | None = None
_client_lock = asyncio.Lock()


async def get_redis() -> Redis:
    global _client
    if _client is None:
        async with _client_lock:
            if _client is None:
                _client = Redis.from_url(
                    settings.redis_url,
                    encoding="utf-8",
                    decode_responses=True,
                    socket_connect_timeout=2,
                    socket_timeout=2,
                )
    return _client


async def close_redis() -> None:
    global _client
    if _client is not None:
        await _client.aclose()
    _client = None


class _MemoryStore:
    """Process-local fallback: fixed-window counters and a revocation set."""

    def __init__(self) -> None:
        self._counters: dict[str, tuple[int, float]] = {}
        self._flags: dict[str, float] = {}

    def _purge(self, now: float) -> None:
        for key, (_, expiry) in list(self._counters.items()):
            if expiry <= now:
                del self._counters[key]
        for key, expiry in list(self._flags.items()):
            if expiry <= now:
                del self._flags[key]

    def incr(self, key: str, ttl_seconds: int) -> int:
        now = time.monotonic()
        self._purge(now)
        count, expiry = self._counters.get(key, (0, now + ttl_seconds))
        count += 1
        self._counters[key] = (count, expiry)
        return count

    def get(self, key: str) -> int:
        now = time.monotonic()
        self._purge(now)
        return self._counters.get(key, (0, 0.0))[0]

    def reset(self, key: str) -> None:
        self._counters.pop(key, None)

    def set_flag(self, key: str, ttl_seconds: int) -> None:
        self._flags[key] = time.monotonic() + ttl_seconds

    def has_flag(self, key: str) -> bool:
        now = time.monotonic()
        self._purge(now)
        return key in self._flags

    def clear(self) -> None:
        self._counters.clear()
        self._flags.clear()


_memory = _MemoryStore()


class CounterStore:
    """Fixed-window counter + flag store, Redis-first with memory fallback.

    Used by the login throttle (Section 28/30) and AI rate limiter (Section 42).
    """

    def __init__(self) -> None:
        self._degraded = False

    @property
    def is_distributed(self) -> bool:
        """False once we have fallen back to process-local state."""
        return not self._degraded

    async def increment(self, key: str, ttl_seconds: int) -> int:
        """Increment a fixed-window counter and return the new value."""
        try:
            client = await get_redis()
            pipeline = client.pipeline()
            pipeline.incr(key)
            pipeline.expire(key, ttl_seconds, nx=True)
            result = await pipeline.execute()
            self._degraded = False
            return int(result[0])
        except (RedisError, OSError):
            self._degraded = True
            return _memory.incr(key, ttl_seconds)

    async def get_count(self, key: str) -> int:
        try:
            client = await get_redis()
            value = await client.get(key)
            self._degraded = False
            return int(value) if value else 0
        except (RedisError, OSError, ValueError):
            self._degraded = True
            return _memory.get(key)

    async def reset(self, key: str) -> None:
        try:
            client = await get_redis()
            await client.delete(key)
            self._degraded = False
        except (RedisError, OSError):
            self._degraded = True
            _memory.reset(key)

    async def set_flag(self, key: str, ttl_seconds: int, value: str = "1") -> None:
        try:
            client = await get_redis()
            await client.set(key, value, ex=max(ttl_seconds, 1))
            self._degraded = False
        except (RedisError, OSError):
            self._degraded = True
            _memory.set_flag(key, ttl_seconds)

    async def get_flag(self, key: str) -> str | None:
        try:
            client = await get_redis()
            value = await client.get(key)
            self._degraded = False
            return value
        except (RedisError, OSError):
            self._degraded = True
            return "1" if _memory.has_flag(key) else None

    async def has_flag(self, key: str) -> bool:
        return await self.get_flag(key) is not None

    async def ttl(self, key: str) -> int:
        try:
            client = await get_redis()
            value = await client.ttl(key)
            self._degraded = False
            return int(value) if value and value > 0 else 0
        except (RedisError, OSError):
            self._degraded = True
            return 0


def reset_memory_fallback() -> None:
    """Test helper: clear process-local state between tests."""
    _memory.clear()
