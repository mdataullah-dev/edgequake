# edgequake.rate_limiter.limiter — Token bucket rate limiter (1:1 with Rust limiter.rs)

from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass, field

from .config import RateLimitConfig

logger = logging.getLogger(__name__)


@dataclass
class _TokenBucket:
    """Token bucket state for a single key (1:1 with Rust TokenBucket)."""

    tokens: float
    capacity: float
    refill_rate: float
    last_refill: float = field(default_factory=time.monotonic)

    @classmethod
    def new(cls, config: RateLimitConfig) -> "_TokenBucket":
        cap = float(config.max_capacity())
        return cls(tokens=cap, capacity=cap, refill_rate=config.refill_rate)

    def refill(self) -> None:
        now = time.monotonic()
        elapsed = now - self.last_refill
        new_tokens = elapsed * self.refill_rate
        self.tokens = min(self.tokens + new_tokens, self.capacity)
        self.last_refill = now

    def try_consume(self, amount: float) -> bool:
        self.refill()
        if self.tokens >= amount:
            self.tokens -= amount
            return True
        return False

    def time_until_available_seconds(self, amount: float) -> float:
        deficit = max(0.0, amount - self.tokens)
        return deficit / self.refill_rate if self.refill_rate > 0 else 0.0


@dataclass
class RateLimitState:
    """Current rate limit state for a key (1:1 with Rust RateLimitState)."""

    available_tokens: int
    capacity: int
    refill_rate: float


class RateLimiter:
    """Token bucket rate limiter (1:1 with Rust RateLimiter)."""

    def __init__(self, config: RateLimitConfig) -> None:
        self._config = config
        self._buckets: dict[str, _TokenBucket] = {}
        self._lock = asyncio.Lock()

    def _get_or_create_bucket(self, key: str) -> _TokenBucket:
        if key not in self._buckets:
            self._buckets[key] = _TokenBucket.new(self._config)
        return self._buckets[key]

    async def check_rate_limit(self, key: str) -> tuple[bool, int | None]:
        """Check if request is allowed. Returns (allowed, retry_after_seconds or None)."""
        return await self.check_rate_limit_with_cost(key, 1.0)

    async def check_rate_limit_with_cost(self, key: str, cost: float) -> tuple[bool, int | None]:
        async with self._lock:
            bucket = self._get_or_create_bucket(key)
            if bucket.try_consume(cost):
                return True, None
            retry_secs = int(bucket.time_until_available_seconds(cost)) + 1
            retry_secs = max(1, min(retry_secs, self._config.window_seconds))
            return False, retry_secs

    async def get_state(self, key: str) -> RateLimitState | None:
        async with self._lock:
            bucket = self._buckets.get(key)
            if not bucket:
                return None
            bucket.refill()  # Ensure remaining count is current
            return RateLimitState(
                available_tokens=int(bucket.tokens),
                capacity=int(bucket.capacity),
                refill_rate=bucket.refill_rate,
            )

    async def reset(self, key: str) -> None:
        async with self._lock:
            self._buckets.pop(key, None)

    async def cleanup_stale_buckets(self, max_age_seconds: float) -> int:
        """Remove buckets not used for max_age_seconds. Returns number removed."""
        now = time.monotonic()
        to_remove = [
            k for k, b in self._buckets.items()
            if (now - b.last_refill) >= max_age_seconds
        ]
        async with self._lock:
            for k in to_remove:
                self._buckets.pop(k, None)
        return len(to_remove)
