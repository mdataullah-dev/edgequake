# edgequake.rate_limiter.middleware — Rate limit middleware (1:1 with Rust middleware.rs)

from __future__ import annotations

import json
import logging
import time

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

from .config import RateLimitConfig
from .limiter import RateLimiter

logger = logging.getLogger(__name__)


def _rate_limit_key(request: Request) -> str:
    """Build key from X-Tenant-ID and X-Workspace-ID (1:1 with Rust)."""
    tenant_id = request.headers.get("X-Tenant-ID") or "default"
    if isinstance(tenant_id, bytes):
        tenant_id = tenant_id.decode("utf-8", errors="replace")
    workspace_id = request.headers.get("X-Workspace-ID")
    if workspace_id is not None and isinstance(workspace_id, bytes):
        workspace_id = workspace_id.decode("utf-8", errors="replace")
    if workspace_id:
        return f"{tenant_id}:{workspace_id}"
    return tenant_id


def _create_rate_limit_response(retry_after_seconds: int) -> Response:
    """429 Too Many Requests with JSON body and Retry-After (1:1 with Rust)."""
    body = {
        "error": "Rate limit exceeded",
        "message": f"Too many requests. Please retry after {retry_after_seconds} seconds.",
        "retry_after_seconds": retry_after_seconds,
    }
    return Response(
        content=json.dumps(body),
        status_code=429,
        media_type="application/json",
        headers={"Retry-After": str(retry_after_seconds)},
    )


class RateLimitMiddleware(BaseHTTPMiddleware):
    """Token-bucket rate limit middleware (1:1 with Rust rate_limit_middleware)."""

    def __init__(self, app, config: RateLimitConfig):
        super().__init__(app)
        self.config = config
        self._limiter = RateLimiter(config)

    @property
    def limiter(self) -> RateLimiter:
        return self._limiter

    async def dispatch(self, request: Request, call_next):
        key = _rate_limit_key(request)
        allowed, retry_after = await self._limiter.check_rate_limit(key)
        if not allowed:
            logger.warning("Rate limit exceeded key=%s retry_after=%s", key, retry_after)
            return _create_rate_limit_response(retry_after or 60)
        response = await call_next(request)
        state = await self._limiter.get_state(key)
        if state is not None:
            response.headers["X-RateLimit-Limit"] = str(state.capacity)
            response.headers["X-RateLimit-Remaining"] = str(state.available_tokens)
            response.headers["X-RateLimit-Reset"] = str(int(time.time()) + self.config.window_seconds)
        return response


async def rate_limit_dependency(request: Request) -> None:
    """Dependency for per-route use; global limiting is via middleware."""
    pass
