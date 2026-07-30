from __future__ import annotations

import pytest

from src.circuit_breaker import CircuitBreaker, CircuitBreakerOpenError, CircuitState


@pytest.mark.asyncio
async def test_initial_state_is_closed():
    cb = CircuitBreaker(name="test")
    assert cb.state == CircuitState.CLOSED
    assert cb.failure_count == 0


@pytest.mark.asyncio
async def test_successful_call_resets_failures():
    cb = CircuitBreaker(name="test")

    async def succeed():
        return "ok"

    for _ in range(5):
        result = await cb.call(succeed)
        assert result == "ok"

    assert cb.state == CircuitState.CLOSED
    assert cb.failure_count == 0


@pytest.mark.asyncio
async def test_failures_open_circuit():
    cb = CircuitBreaker(
        name="test",
        failure_threshold=3,
        recovery_timeout=60.0,
    )

    async def fail():
        raise ValueError("db error")

    for _ in range(3):
        with pytest.raises(ValueError, match="db error"):
            await cb.call(fail)

    assert cb.state == CircuitState.OPEN
    assert cb.failure_count == 3


@pytest.mark.asyncio
async def test_open_circuit_fails_fast():
    cb = CircuitBreaker(
        name="test",
        failure_threshold=2,
        recovery_timeout=60.0,
    )

    async def fail():
        raise ValueError("error")

    for _ in range(2):
        with pytest.raises(ValueError):
            await cb.call(fail)

    assert cb.state == CircuitState.OPEN

    async def would_succeed():
        return "should not reach"

    with pytest.raises(CircuitBreakerOpenError):
        await cb.call(would_succeed)


@pytest.mark.asyncio
async def test_open_circuit_calls_fallback():
    cb = CircuitBreaker(
        name="test",
        failure_threshold=2,
        recovery_timeout=60.0,
    )

    async def fail():
        raise ValueError("error")

    for _ in range(2):
        with pytest.raises(ValueError):
            await cb.call(fail)

    async def fallback():
        return "fallback_value"

    result = await cb.call(fail, fallback=fallback)
    assert result == "fallback_value"


@pytest.mark.asyncio
async def test_half_open_recovers_on_success():
    cb = CircuitBreaker(
        name="test",
        failure_threshold=2,
        recovery_timeout=0.01,
        half_open_max_requests=2,
    )

    async def fail():
        raise ValueError("error")

    for _ in range(2):
        with pytest.raises(ValueError):
            await cb.call(fail)

    assert cb.state == CircuitState.OPEN

    import asyncio

    await asyncio.sleep(0.02)

    async def succeed():
        return "recovered"

    result = await cb.call(succeed)
    assert result == "recovered"
    assert cb.state == CircuitState.CLOSED
    assert cb.failure_count == 0


@pytest.mark.asyncio
async def test_half_open_failure_reopens():
    cb = CircuitBreaker(
        name="test",
        failure_threshold=2,
        recovery_timeout=0.01,
        half_open_max_requests=2,
    )

    async def fail():
        raise ValueError("error")

    for _ in range(2):
        with pytest.raises(ValueError):
            await cb.call(fail)

    import asyncio

    await asyncio.sleep(0.02)

    with pytest.raises(ValueError):
        await cb.call(fail)

    assert cb.state == CircuitState.OPEN


@pytest.mark.asyncio
async def test_half_open_success_closes():
    cb = CircuitBreaker(
        name="test",
        failure_threshold=2,
        recovery_timeout=0.01,
        half_open_max_requests=1,
    )

    async def fail():
        raise ValueError("error")

    for _ in range(2):
        with pytest.raises(ValueError):
            await cb.call(fail)

    import asyncio

    await asyncio.sleep(0.02)

    async def succeed():
        return "recovered"

    result = await cb.call(succeed)
    assert result == "recovered"
    assert cb.state == CircuitState.CLOSED

    result = await cb.call(succeed)
    assert result == "recovered"


@pytest.mark.asyncio
async def test_reset():
    cb = CircuitBreaker(
        name="test",
        failure_threshold=2,
    )

    async def fail():
        raise ValueError("error")

    for _ in range(2):
        with pytest.raises(ValueError):
            await cb.call(fail)

    assert cb.state == CircuitState.OPEN

    await cb.reset()
    assert cb.state == CircuitState.CLOSED
    assert cb.failure_count == 0


@pytest.mark.asyncio
async def test_half_open_failure_fallback():
    cb = CircuitBreaker(
        name="test",
        failure_threshold=2,
        recovery_timeout=0.01,
        half_open_max_requests=2,
    )

    async def fail():
        raise ValueError("error")

    for _ in range(2):
        with pytest.raises(ValueError):
            await cb.call(fail)

    import asyncio

    await asyncio.sleep(0.02)

    async def fallback():
        return "fallback_value"

    with pytest.raises(ValueError):
        await cb.call(fail, fallback=fallback)

    assert cb.state == CircuitState.OPEN


@pytest.mark.asyncio
async def test_no_fallback_raises_open_error():
    cb = CircuitBreaker(
        name="test",
        failure_threshold=1,
        recovery_timeout=60.0,
    )

    async def fail():
        raise ValueError("error")

    with pytest.raises(ValueError):
        await cb.call(fail)

    with pytest.raises(CircuitBreakerOpenError, match="test"):
        await cb.call(fail)
