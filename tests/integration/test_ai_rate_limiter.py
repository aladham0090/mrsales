"""AIRateLimiter unit behavior — Section 42.

Circuit breaker and per-customer limits tested directly against a
CounterStore, independent of the full gateway/agent stack.
"""

from __future__ import annotations

import uuid

import pytest

from app.ai.rate_limiter import AIRateLimiter
from app.core.exceptions import RateLimitException
from app.core.redis_client import CounterStore, reset_memory_fallback

pytestmark = pytest.mark.asyncio


@pytest.fixture(autouse=True)
def _clean_memory_fallback():
    reset_memory_fallback()
    yield
    reset_memory_fallback()


async def test_session_message_cap_is_a_hard_ceiling():
    limiter = AIRateLimiter()
    limiter.assert_session_not_exhausted(0)  # does not raise
    with pytest.raises(RateLimitException):
        limiter.assert_session_not_exhausted(100_000)


async def test_circuit_breaker_opens_after_error_threshold_and_blocks_new_calls():
    from app.core.config import settings

    limiter = AIRateLimiter(store=CounterStore())
    for _ in range(settings.ai_circuit_breaker_error_threshold):
        await limiter.record_error()

    with pytest.raises(RateLimitException) as excinfo:
        await limiter.assert_allowed(uuid.uuid4(), is_verified=True)
    assert excinfo.value.error_code == "AI_CIRCUIT_OPEN"


async def test_circuit_breaker_stays_closed_below_threshold():
    from app.core.config import settings

    limiter = AIRateLimiter(store=CounterStore())
    for _ in range(settings.ai_circuit_breaker_error_threshold - 1):
        await limiter.record_error()

    await limiter.assert_allowed(uuid.uuid4(), is_verified=True)  # does not raise


async def test_unverified_customer_gets_the_tighter_limit():
    from app.core.config import settings

    limiter = AIRateLimiter(store=CounterStore())
    customer_id = uuid.uuid4()

    for _ in range(settings.ai_rate_limit_unverified_per_minute):
        await limiter.assert_allowed(customer_id, is_verified=False)
        await limiter.record_call(customer_id)

    with pytest.raises(RateLimitException) as excinfo:
        await limiter.assert_allowed(customer_id, is_verified=False)
    assert excinfo.value.error_code == "AI_RATE_LIMITED_MINUTE"


async def test_verified_and_unverified_limits_are_independent_per_customer():
    from app.core.config import settings

    limiter = AIRateLimiter(store=CounterStore())
    unverified_customer = uuid.uuid4()
    verified_customer = uuid.uuid4()

    for _ in range(settings.ai_rate_limit_unverified_per_minute):
        await limiter.assert_allowed(unverified_customer, is_verified=False)
        await limiter.record_call(unverified_customer)

    # A different customer, even if verified-limit-eligible, is unaffected.
    await limiter.assert_allowed(verified_customer, is_verified=True)
