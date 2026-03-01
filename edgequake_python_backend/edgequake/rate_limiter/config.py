# edgequake.rate_limiter.config — Rate limit config (1:1 with Rust config.rs)

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class RateLimitConfig:
    """Rate limiting configuration (1:1 with Rust RateLimitConfig)."""

    requests_per_window: int = 100
    window_seconds: int = 60
    burst_size: int = 20
    refill_rate: float = 100.0 / 60.0  # ~1.67 tokens/second

    @classmethod
    def new(cls, requests_per_window: int, window_seconds: int) -> "RateLimitConfig":
        refill_rate = requests_per_window / window_seconds
        burst_size = max(0, requests_per_window // 5)  # 20% of limit
        return cls(
            requests_per_window=requests_per_window,
            window_seconds=window_seconds,
            burst_size=burst_size,
            refill_rate=refill_rate,
        )

    @classmethod
    def strict(cls, requests_per_window: int, window_seconds: int) -> "RateLimitConfig":
        refill_rate = requests_per_window / window_seconds
        return cls(
            requests_per_window=requests_per_window,
            window_seconds=window_seconds,
            burst_size=0,
            refill_rate=refill_rate,
        )

    @classmethod
    def lenient(cls, requests_per_window: int, window_seconds: int) -> "RateLimitConfig":
        refill_rate = requests_per_window / window_seconds
        burst_size = requests_per_window // 2  # 50%
        return cls(
            requests_per_window=requests_per_window,
            window_seconds=window_seconds,
            burst_size=burst_size,
            refill_rate=refill_rate,
        )

    def window_duration_seconds(self) -> float:
        return float(self.window_seconds)

    def max_capacity(self) -> int:
        return self.requests_per_window + self.burst_size


@dataclass
class TierConfig:
    """Tier-based rate limit configs (1:1 with Rust TierConfig)."""

    free: RateLimitConfig = field(default_factory=lambda: RateLimitConfig.new(10, 60))
    basic: RateLimitConfig = field(default_factory=lambda: RateLimitConfig.new(100, 60))
    premium: RateLimitConfig = field(default_factory=lambda: RateLimitConfig.new(1000, 60))
    enterprise: RateLimitConfig = field(default_factory=lambda: RateLimitConfig.new(10000, 60))
