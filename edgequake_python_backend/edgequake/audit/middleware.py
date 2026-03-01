# edgequake.audit.middleware — Request audit logging with correlation ID (1:1 with Rust audit)

from __future__ import annotations

import time
import logging
from uuid import uuid4

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request

from .event import AuditEvent, AuditEventType, AuditResult, AuditSeverity

logger = logging.getLogger("edgequake.audit")

# Header for correlation ID (request tracing)
REQUEST_ID_HEADER = "X-Request-ID"


def _request_id(request: Request) -> str:
    """Get or generate correlation ID (1:1 with Rust request_id)."""
    rid = request.headers.get(REQUEST_ID_HEADER)
    if rid:
        return rid.strip()
    return str(uuid4())


def _event_type_from_path(path: str, method: str) -> AuditEventType:
    """Map path/method to AuditEventType (1:1 with Rust event classification)."""
    path_lower = path.lower()
    if path_lower.startswith("/api/v1/auth") or path_lower.startswith("/auth"):
        if "login" in path_lower or method == "POST":
            return AuditEventType.Authentication
        return AuditEventType.Authentication
    if path_lower.startswith("/api/v1/documents") or path_lower.startswith("/documents"):
        if method in ("POST", "PUT"):
            return AuditEventType.DocumentUpload
        return AuditEventType.DocumentQuery
    if path_lower.startswith("/api/v1/query") or "query" in path_lower:
        return AuditEventType.DocumentQuery
    if "graph" in path_lower:
        return AuditEventType.GraphTraversal
    if path_lower.startswith("/api/v1/tenants") or "tenant" in path_lower:
        return AuditEventType.TenantAccess
    if path_lower.startswith("/api/v1/workspaces") or "workspace" in path_lower:
        return AuditEventType.WorkspaceAccess
    if path_lower.startswith("/api/v1/tasks") or "task" in path_lower:
        return AuditEventType.DocumentUpload
    return AuditEventType.Authorization


def _result_from_status(status_code: int) -> AuditResult:
    """Map HTTP status to AuditResult (1:1 with Rust)."""
    if 200 <= status_code < 300:
        return AuditResult.Success
    if status_code == 429:
        return AuditResult.Blocked
    if 400 <= status_code < 500:
        return AuditResult.Blocked
    return AuditResult.Failure


def _severity_from_status(status_code: int) -> AuditSeverity:
    if 200 <= status_code < 300:
        return AuditSeverity.Low
    if status_code == 429:
        return AuditSeverity.Medium
    if 400 <= status_code < 500:
        return AuditSeverity.Medium
    return AuditSeverity.High


class AuditLogMiddleware(BaseHTTPMiddleware):
    """Log every request as AuditEvent with correlation ID (1:1 with Rust audit)."""

    async def dispatch(self, request: Request, call_next):
        request_id = _request_id(request)
        start = time.perf_counter()
        tenant = request.headers.get("X-Tenant-ID") or "default"
        workspace = request.headers.get("X-Workspace-ID")
        user_id = None
        if hasattr(request.state, "user_id"):
            user_id = getattr(request.state, "user_id", None)
        client_host = request.client.host if request.client else None
        forwarded = request.headers.get("X-Forwarded-For")
        ip = (forwarded.split(",")[0].strip() if forwarded else None) or client_host
        user_agent = request.headers.get("User-Agent")

        response = await call_next(request)
        duration_ms = int((time.perf_counter() - start) * 1000)
        status = response.status_code

        event_type = _event_type_from_path(request.url.path, request.method)
        event_action = f"{request.method} {request.url.path}"
        result = _result_from_status(status)
        severity = _severity_from_status(status)

        event = (
            AuditEvent.new(tenant, event_type, event_action, result)
            .with_request_context(ip=ip, user_agent=user_agent, request_id=request_id)
            .with_duration(duration_ms)
            .with_severity(severity)
        )
        if workspace:
            event.with_workspace(workspace)
        if user_id:
            event.with_user(str(user_id))
        event.metadata = {
            "method": request.method,
            "path": request.url.path,
            "status_code": status,
        }

        audit_logger = getattr(request.app.state, "audit_logger", None)
        if audit_logger and hasattr(audit_logger, "log"):
            audit_logger.log(event)
        else:
            logger.info(
                "audit request_id=%s method=%s path=%s status=%s duration_ms=%s tenant=%s workspace=%s",
                request_id, request.method, request.url.path, status, duration_ms, tenant, workspace,
                extra={"audit_event": event.to_log_dict()},
            )

        response.headers[REQUEST_ID_HEADER] = request_id
        return response
