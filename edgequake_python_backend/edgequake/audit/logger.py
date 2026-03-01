# edgequake.audit.logger — Async audit logger (1:1 with Rust logger.rs)

from __future__ import annotations

import asyncio
import json
import logging
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from .event import AuditEvent

logger = logging.getLogger("edgequake.audit")


@dataclass
class AuditQuery:
    """Query audit logs with filters (1:1 with Rust AuditQuery)."""
    tenant_id: Optional[str] = None
    workspace_id: Optional[str] = None
    user_id: Optional[str] = None
    event_type: Optional[str] = None
    result: Optional[str] = None
    severity: Optional[str] = None
    limit: int = 100


class AuditLogger:
    """Async audit logger: non-blocking log(), optional DB write (1:1 with Rust AuditLogger)."""

    def __init__(self, pool: Any = None) -> None:
        self._pool = pool
        self._queue: asyncio.Queue[AuditEvent] = asyncio.Queue()
        self._worker_task: Optional[asyncio.Task[None]] = None

    def start(self) -> None:
        """Start background worker (call once after construction)."""
        if self._worker_task is None or self._worker_task.done():
            self._worker_task = asyncio.create_task(self._worker())

    def log(self, event: AuditEvent) -> None:
        """Log an audit event (non-blocking)."""
        try:
            self._queue.put_nowait(event)
        except asyncio.QueueFull:
            logger.error("Audit queue full, dropping event id=%s", event.id)

    async def log_sync(self, event: AuditEvent) -> None:
        """Log and wait for write (blocking)."""
        if self._pool:
            await self._write_audit_event(event)
        else:
            _log_event_structured(event)

    async def _worker(self) -> None:
        while True:
            try:
                event = await self._queue.get()
                if self._pool:
                    await self._write_audit_event(event)
                else:
                    _log_event_structured(event)
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.exception("Failed to write audit event: %s", e)

    async def _write_audit_event(self, event: AuditEvent) -> None:
        """Write event to storage or structured log (1:1 with Rust write_audit_event)."""
        try:
            if self._pool and hasattr(self._pool, "execute"):
                await self._execute_insert(self._pool, event)
            else:
                _log_event_structured(event)
        except Exception as e:
            logger.error("Failed to write audit event id=%s: %s", event.id, e)
            _log_event_structured(event)

    async def _execute_insert(self, pool: Any, event: AuditEvent) -> None:
        """Execute INSERT into audit_logs when pool provides execute(). Override or extend for DB."""
        _log_event_structured(event)

    async def shutdown(self) -> None:
        """Stop the background worker."""
        if self._worker_task and not self._worker_task.done():
            self._worker_task.cancel()
            try:
                await self._worker_task
            except asyncio.CancelledError:
                pass


def _log_event_structured(event: AuditEvent) -> None:
    """Emit one audit event as structured log (tracing equivalent)."""
    d = event.to_log_dict()
    msg = "audit event_id=%s tenant_id=%s event_type=%s event_action=%s result=%s request_id=%s" % (
        d["id"], d["tenant_id"], d["event_type"], d["event_action"], d["result"], d.get("request_id") or "",
    )
    logger.info(msg, extra={"audit_event": d})


async def query_audit_logs(pool: Any, query: AuditQuery) -> List[AuditEvent]:
    """Query audit logs (1:1 with Rust query_audit_logs). Placeholder returns []."""
    return []
