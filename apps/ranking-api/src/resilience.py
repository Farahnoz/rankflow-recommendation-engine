"""
Resilience wrappers — circuit breakers for external dependencies.

M8: Circuit breakers for Redis, PostgreSQL, and downstream calls.
"""

from __future__ import annotations

from typing import Any, Callable, Optional

import structlog

from src.circuit_breaker import CircuitBreaker, CircuitBreakerOpenError

logger = structlog.get_logger()

redis_circuit_breaker = CircuitBreaker(
    name="redis",
    failure_threshold=3,
    recovery_timeout=15.0,
    half_open_max_requests=2,
)

postgres_circuit_breaker = CircuitBreaker(
    name="postgresql",
    failure_threshold=5,
    recovery_timeout=30.0,
    half_open_max_requests=3,
)


async def call_with_circuit_breaker(
    cb: CircuitBreaker,
    fn: Callable[..., Any],
    *args: Any,
    fallback_name: str = "default",
    fallback_fn: Optional[Callable[..., Any]] = None,
    **kwargs: Any,
) -> Any:
    try:
        return await cb.call(fn, *args, fallback=fallback_fn, **kwargs)
    except CircuitBreakerOpenError:
        logger.warning(
            "circuit_breaker_open",
            circuit=cb.name,
            fallback=fallback_name,
        )
        if fallback_fn is not None:
            return await fallback_fn(*args, **kwargs)
        raise
