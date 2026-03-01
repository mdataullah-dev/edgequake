# edgequake.audit.event — Audit event types (1:1 with Rust event.rs)

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, Optional
from uuid import UUID, uuid4


class AuditEventType(str, Enum):
    """Type of audit event (1:1 with Rust AuditEventType)."""
    Authentication = "Authentication"
    Authorization = "Authorization"
    DocumentUpload = "DocumentUpload"
    DocumentQuery = "DocumentQuery"
    GraphTraversal = "GraphTraversal"
    TenantAccess = "TenantAccess"
    WorkspaceAccess = "WorkspaceAccess"
    RateLimitExceeded = "RateLimitExceeded"
    SecurityViolation = "SecurityViolation"
    DataExport = "DataExport"
    ConfigChange = "ConfigChange"


class AuditResult(str, Enum):
    """Result of the audited operation (1:1 with Rust AuditResult)."""
    Success = "Success"
    Failure = "Failure"
    Blocked = "Blocked"
    Warning = "Warning"


class AuditSeverity(str, Enum):
    """Severity level (1:1 with Rust AuditSeverity)."""
    Low = "Low"
    Medium = "Medium"
    High = "High"
    Critical = "Critical"


@dataclass
class AuditEvent:
    """Complete audit event with all context (1:1 with Rust AuditEvent)."""

    id: UUID
    timestamp: datetime
    tenant_id: str
    workspace_id: Optional[str] = None
    user_id: Optional[str] = None
    event_type: AuditEventType = AuditEventType.Authorization
    event_category: str = "General"
    event_action: str = ""
    resource_type: Optional[str] = None
    resource_id: Optional[str] = None
    result: AuditResult = AuditResult.Success
    severity: AuditSeverity = AuditSeverity.Medium
    ip_address: Optional[str] = None
    user_agent: Optional[str] = None
    request_id: Optional[str] = None
    session_id: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)
    error_message: Optional[str] = None
    retention_days: int = 90
    duration_ms: Optional[int] = None

    @classmethod
    def new(
        cls,
        tenant_id: str,
        event_type: AuditEventType,
        event_action: str,
        result: AuditResult,
    ) -> "AuditEvent":
        return cls(
            id=uuid4(),
            timestamp=datetime.now(timezone.utc),
            tenant_id=tenant_id,
            event_type=event_type,
            event_action=event_action,
            result=result,
        )

    def with_workspace(self, workspace_id: str) -> "AuditEvent":
        self.workspace_id = workspace_id
        return self

    def with_user(self, user_id: str) -> "AuditEvent":
        self.user_id = user_id
        return self

    def with_severity(self, severity: AuditSeverity) -> "AuditEvent":
        self.severity = severity
        return self

    def with_resource(self, resource_type: str, resource_id: str) -> "AuditEvent":
        self.resource_type = resource_type
        self.resource_id = resource_id
        return self

    def with_request_context(
        self,
        ip: Optional[str] = None,
        user_agent: Optional[str] = None,
        request_id: Optional[str] = None,
    ) -> "AuditEvent":
        self.ip_address = ip
        self.user_agent = user_agent
        self.request_id = request_id
        return self

    def with_metadata(self, metadata: Dict[str, Any]) -> "AuditEvent":
        self.metadata = metadata
        return self

    def with_error(self, error_message: str) -> "AuditEvent":
        self.error_message = error_message
        self.result = AuditResult.Failure
        return self

    def with_duration(self, duration_ms: int) -> "AuditEvent":
        self.duration_ms = duration_ms
        return self

    def to_log_dict(self) -> Dict[str, Any]:
        """Structured dict for logging (JSON-serializable)."""
        return {
            "id": str(self.id),
            "timestamp": self.timestamp.isoformat(),
            "tenant_id": self.tenant_id,
            "workspace_id": self.workspace_id,
            "user_id": self.user_id,
            "event_type": self.event_type.value,
            "event_category": self.event_category,
            "event_action": self.event_action,
            "resource_type": self.resource_type,
            "resource_id": self.resource_id,
            "result": self.result.value,
            "severity": self.severity.value,
            "ip_address": self.ip_address,
            "user_agent": self.user_agent,
            "request_id": self.request_id,
            "session_id": self.session_id,
            "metadata": self.metadata,
            "error_message": self.error_message,
            "retention_days": self.retention_days,
            "duration_ms": self.duration_ms,
        }


class AuditEventBuilder:
    """Builder for audit events (1:1 with Rust AuditEventBuilder)."""

    def __init__(self, tenant_id: str, event_type: AuditEventType, event_action: str) -> None:
        self.event = AuditEvent.new(tenant_id, event_type, event_action, AuditResult.Success)

    @classmethod
    def new(cls, tenant_id: str, event_type: AuditEventType, event_action: str) -> "AuditEventBuilder":
        return cls(tenant_id, event_type, event_action)

    def workspace(self, workspace_id: str) -> "AuditEventBuilder":
        self.event.workspace_id = workspace_id
        return self

    def user(self, user_id: str) -> "AuditEventBuilder":
        self.event.user_id = user_id
        return self

    def category(self, category: str) -> "AuditEventBuilder":
        self.event.event_category = category
        return self

    def resource(self, resource_type: str, resource_id: str) -> "AuditEventBuilder":
        self.event.resource_type = resource_type
        self.event.resource_id = resource_id
        return self

    def result(self, result: AuditResult) -> "AuditEventBuilder":
        self.event.result = result
        return self

    def severity(self, severity: AuditSeverity) -> "AuditEventBuilder":
        self.event.severity = severity
        return self

    def ip_address(self, ip: str) -> "AuditEventBuilder":
        self.event.ip_address = ip
        return self

    def user_agent(self, user_agent: str) -> "AuditEventBuilder":
        self.event.user_agent = user_agent
        return self

    def request_id(self, request_id: str) -> "AuditEventBuilder":
        self.event.request_id = request_id
        return self

    def metadata(self, metadata: Dict[str, Any]) -> "AuditEventBuilder":
        self.event.metadata = metadata
        return self

    def error(self, error_message: str) -> "AuditEventBuilder":
        self.event.error_message = error_message
        self.event.result = AuditResult.Failure
        return self

    def duration_ms(self, duration_ms: int) -> "AuditEventBuilder":
        self.event.duration_ms = duration_ms
        return self

    def build(self) -> AuditEvent:
        return self.event
