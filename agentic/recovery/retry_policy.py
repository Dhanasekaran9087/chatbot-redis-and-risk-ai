"""
Retry policies and circuit breaker implementation.

Provides:
- Exponential backoff
- Jitter
- Circuit breaker pattern
- Custom retry strategies
"""

import asyncio
import random
from datetime import datetime, timedelta
from enum import Enum
from typing import Any, Callable, Optional, TypeVar

from pydantic import BaseModel, Field
from tenacity import (
    AsyncRetrying,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

T = TypeVar("T")


class CircuitState(str, Enum):
    """Circuit breaker states."""

    CLOSED = "closed"  # Normal operation
    OPEN = "open"  # Failing, reject requests
    HALF_OPEN = "half_open"  # Testing recovery


class RetryStrategy(str, Enum):
    """Retry strategies."""

    EXPONENTIAL_BACKOFF = "exponential_backoff"
    LINEAR_BACKOFF = "linear_backoff"
    FIXED_DELAY = "fixed_delay"
    NO_RETRY = "no_retry"


class RetryConfig(BaseModel):
    """Configuration for retry behavior."""

    strategy: RetryStrategy = Field(default=RetryStrategy.EXPONENTIAL_BACKOFF)
    max_attempts: int = Field(default=3, ge=1)
    initial_delay_seconds: float = Field(default=1.0, ge=0)
    max_delay_seconds: float = Field(default=60.0, ge=0)
    exponential_base: float = Field(default=2.0, ge=1.0)
    jitter: bool = Field(default=True)
    timeout_seconds: Optional[float] = Field(default=None)


class CircuitBreakerConfig(BaseModel):
    """Configuration for circuit breaker."""

    failure_threshold: int = Field(default=5, description="Failures before opening")
    success_threshold: int = Field(default=2, description="Successes to close from half-open")
    timeout_seconds: int = Field(default=60, description="Time before trying half-open")
    half_open_max_calls: int = Field(default=3, description="Max calls in half-open state")


class CircuitBreaker:
    """
    Circuit breaker implementation for preventing cascading failures.
    """

    def __init__(self, config: CircuitBreakerConfig):
        self.config = config
        self.state = CircuitState.CLOSED
        self.failure_count = 0
        self.success_count = 0
        self.last_failure_time: Optional[datetime] = None
        self.half_open_calls = 0

    def can_execute(self) -> bool:
        """Check if request can be executed."""
        if self.state == CircuitState.CLOSED:
            return True

        if self.state == CircuitState.OPEN:
            # Check if timeout has elapsed
            if self.last_failure_time:
                timeout_delta = timedelta(seconds=self.config.timeout_seconds)
                if datetime.utcnow() - self.last_failure_time >= timeout_delta:
                    # Transition to half-open
                    self.state = CircuitState.HALF_OPEN
                    self.half_open_calls = 0
                    return True
            return False

        if self.state == CircuitState.HALF_OPEN:
            # Allow limited calls in half-open state
            if self.half_open_calls < self.config.half_open_max_calls:
                self.half_open_calls += 1
                return True
            return False

        return False

    def record_success(self) -> None:
        """Record a successful call."""
        if self.state == CircuitState.HALF_OPEN:
            self.success_count += 1
            if self.success_count >= self.config.success_threshold:
                # Close the circuit
                self.state = CircuitState.CLOSED
                self.failure_count = 0
                self.success_count = 0
        else:
            # Reset failure count on success
            self.failure_count = 0

    def record_failure(self) -> None:
        """Record a failed call."""
        self.last_failure_time = datetime.utcnow()
        self.failure_count += 1

        if self.state == CircuitState.HALF_OPEN:
            # Any failure in half-open goes back to open
            self.state = CircuitState.OPEN
            self.success_count = 0
        elif self.state == CircuitState.CLOSED:
            if self.failure_count >= self.config.failure_threshold:
                # Open the circuit
                self.state = CircuitState.OPEN


class RetryPolicy:
    """
    Retry policy with exponential backoff and jitter.
    """

    def __init__(self, config: RetryConfig):
        self.config = config

    def calculate_delay(self, attempt: int) -> float:
        """Calculate delay for a given attempt number."""
        if self.config.strategy == RetryStrategy.NO_RETRY:
            return 0

        if self.config.strategy == RetryStrategy.FIXED_DELAY:
            delay = self.config.initial_delay_seconds

        elif self.config.strategy == RetryStrategy.LINEAR_BACKOFF:
            delay = self.config.initial_delay_seconds * attempt

        else:  # EXPONENTIAL_BACKOFF
            delay = self.config.initial_delay_seconds * (
                self.config.exponential_base ** (attempt - 1)
            )

        # Cap at max delay
        delay = min(delay, self.config.max_delay_seconds)

        # Add jitter if enabled
        if self.config.jitter:
            delay = delay * (0.5 + random.random() * 0.5)

        return delay

    async def execute_with_retry(
        self,
        func: Callable[..., Any],
        *args: Any,
        **kwargs: Any,
    ) -> Any:
        """
        Execute a function with retry logic.
        """
        if self.config.strategy == RetryStrategy.NO_RETRY:
            return await func(*args, **kwargs)

        last_exception = None

        for attempt in range(1, self.config.max_attempts + 1):
            try:
                # Apply timeout if configured
                if self.config.timeout_seconds:
                    return await asyncio.wait_for(
                        func(*args, **kwargs),
                        timeout=self.config.timeout_seconds,
                    )
                else:
                    return await func(*args, **kwargs)

            except Exception as e:
                last_exception = e

                # Don't retry on last attempt
                if attempt >= self.config.max_attempts:
                    break

                # Calculate delay
                delay = self.calculate_delay(attempt)

                # Wait before retry
                await asyncio.sleep(delay)

        # All retries exhausted
        raise last_exception


class RetryWithCircuitBreaker:
    """
    Combines retry policy with circuit breaker.
    """

    def __init__(
        self,
        retry_config: RetryConfig,
        circuit_breaker_config: CircuitBreakerConfig,
    ):
        self.retry_policy = RetryPolicy(retry_config)
        self.circuit_breaker = CircuitBreaker(circuit_breaker_config)

    async def execute(
        self,
        func: Callable[..., Any],
        *args: Any,
        **kwargs: Any,
    ) -> Any:
        """
        Execute function with both retry and circuit breaker.
        """
        # Check circuit breaker
        if not self.circuit_breaker.can_execute():
            raise Exception("Circuit breaker is OPEN")

        try:
            # Execute with retry
            result = await self.retry_policy.execute_with_retry(func, *args, **kwargs)

            # Record success
            self.circuit_breaker.record_success()

            return result

        except Exception as e:
            # Record failure
            self.circuit_breaker.record_failure()
            raise e


# Decorator for easy retry
def with_retry(config: Optional[RetryConfig] = None):
    """Decorator to add retry logic to async functions."""
    if config is None:
        config = RetryConfig()

    def decorator(func: Callable[..., Any]) -> Callable[..., Any]:
        policy = RetryPolicy(config)

        async def wrapper(*args: Any, **kwargs: Any) -> Any:
            return await policy.execute_with_retry(func, *args, **kwargs)

        return wrapper

    return decorator


def with_circuit_breaker(config: Optional[CircuitBreakerConfig] = None):
    """Decorator to add circuit breaker to async functions."""
    if config is None:
        config = CircuitBreakerConfig()

    breaker = CircuitBreaker(config)

    def decorator(func: Callable[..., Any]) -> Callable[..., Any]:
        async def wrapper(*args: Any, **kwargs: Any) -> Any:
            if not breaker.can_execute():
                raise Exception("Circuit breaker is OPEN")

            try:
                result = await func(*args, **kwargs)
                breaker.record_success()
                return result
            except Exception as e:
                breaker.record_failure()
                raise e

        return wrapper

    return decorator
