"""AI rate limiting and circuit breaker — Section 42.

Three independent limits, all fixed-window counters in Redis (falling back to
a process-local store if Redis is unreachable, per `CounterStore` — a limit
hit never crashes the session, and being unreachable never fails open):

  * per-customer/minute and per-customer/day — tighter for unverified
    customers than verified ones;
  * per-session total messages, a hard ceiling independent of time;
  * a global circuit breaker keyed on the AI error rate over a rolling
    window, so a struggling upstream provider degrades gracefully across
    every session rather than each session discovering it independently.

All thresholds are read from `settings` (backed by env vars) so they change
without a redeploy, per Section 42's requirement.
"""

from __future__ import annotations

import uuid

from app.core.config import settings
from app.core.exceptions import RateLimitException
from app.core.redis_client import CounterStore

_MINUTE = 60
_DAY = 86400
_CUSTOMER_MINUTE_PREFIX = "ai:rl:customer:minute:"
_CUSTOMER_DAY_PREFIX = "ai:rl:customer:day:"
_CIRCUIT_ERROR_PREFIX = "ai:circuit:errors"
_CIRCUIT_OPEN_KEY = "ai:circuit:open"


class AIRateLimiter:
    def __init__(self, store: CounterStore | None = None) -> None:
        self._store = store or CounterStore()

    async def assert_allowed(
        self, customer_id: uuid.UUID, *, is_verified: bool
    ) -> None:
        """Raises RateLimitException before any LLM call is made."""
        await self._assert_circuit_closed()

        per_minute = (
            settings.ai_rate_limit_per_minute
            if is_verified
            else settings.ai_rate_limit_unverified_per_minute
        )
        per_day = (
            settings.ai_rate_limit_per_day
            if is_verified
            else settings.ai_rate_limit_unverified_per_day
        )

        minute_key = f"{_CUSTOMER_MINUTE_PREFIX}{customer_id}"
        day_key = f"{_CUSTOMER_DAY_PREFIX}{customer_id}"

        minute_count = await self._store.get_count(minute_key)
        if minute_count >= per_minute:
            retry_after = await self._store.ttl(minute_key) or _MINUTE
            raise RateLimitException(
                "You're sending messages a bit fast. Please wait a moment.",
                error_code="AI_RATE_LIMITED_MINUTE",
                details={"retry_after_seconds": retry_after},
            )
        day_count = await self._store.get_count(day_key)
        if day_count >= per_day:
            retry_after = await self._store.ttl(day_key) or _DAY
            raise RateLimitException(
                "You've reached today's message limit for the assistant.",
                error_code="AI_RATE_LIMITED_DAY",
                details={"retry_after_seconds": retry_after},
            )

    async def record_call(self, customer_id: uuid.UUID) -> None:
        """Call once per accepted message, after `assert_allowed` passes."""
        await self._store.increment(f"{_CUSTOMER_MINUTE_PREFIX}{customer_id}", _MINUTE)
        await self._store.increment(f"{_CUSTOMER_DAY_PREFIX}{customer_id}", _DAY)

    def assert_session_not_exhausted(self, ai_message_count: int) -> None:
        """Cheap synchronous check against the counter already on the
        ChatSession row — no separate Redis round trip needed."""
        if ai_message_count >= settings.ai_rate_limit_session_max_messages:
            raise RateLimitException(
                "This conversation has reached its message limit. Please "
                "start a new session.",
                error_code="AI_RATE_LIMITED_SESSION",
            )

    # --- circuit breaker ----------------------------------------------------

    async def _assert_circuit_closed(self) -> None:
        if await self._store.has_flag(_CIRCUIT_OPEN_KEY):
            retry_after = await self._store.ttl(_CIRCUIT_OPEN_KEY) or (
                settings.ai_circuit_breaker_cooldown_seconds
            )
            raise RateLimitException(
                "The assistant is temporarily unavailable due to high error "
                "rates. Please try again shortly.",
                error_code="AI_CIRCUIT_OPEN",
                details={"retry_after_seconds": retry_after},
            )

    async def record_error(self) -> None:
        count = await self._store.increment(
            _CIRCUIT_ERROR_PREFIX, settings.ai_circuit_breaker_window_seconds
        )
        if count >= settings.ai_circuit_breaker_error_threshold:
            await self._store.set_flag(
                _CIRCUIT_OPEN_KEY, settings.ai_circuit_breaker_cooldown_seconds
            )
