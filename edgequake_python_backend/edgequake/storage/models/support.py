# edgequake.storage.models.support — FailedChunk, PdfDocument, Metrics, Audit, Cost, Budget (1:1 with Rust 021/022/016/012 + costs)

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, Optional
from uuid import UUID

from pydantic import BaseModel, Field


class FailedChunk(BaseModel):
    """failed_chunks table (021)."""

    id: UUID
    document_id: str
    workspace_id: UUID
    tenant_id: Optional[UUID] = None
    chunk_index: int
    chunk_id: str
    error_message: str
    was_timeout: bool = False
    retry_attempts: int = 0
    processing_time_ms: Optional[int] = None
    status: str = "pending"
    failed_at: datetime = Field(default_factory=datetime.utcnow)
    retry_scheduled_at: Optional[datetime] = None
    last_retry_at: Optional[datetime] = None
    resolved_at: Optional[datetime] = None

    model_config = {"from_attributes": True}


class PdfDocument(BaseModel):
    """pdf_documents table (022)."""

    pdf_id: UUID
    workspace_id: UUID
    document_id: Optional[UUID] = None
    filename: str
    content_type: str = "application/pdf"
    file_size_bytes: int
    sha256_checksum: str
    page_count: Optional[int] = None
    processing_status: str = "pending"
    extraction_method: Optional[str] = None
    vision_model: Optional[str] = None
    markdown_content: Optional[str] = None
    extraction_errors: Optional[Dict[str, Any]] = None
    created_at: datetime = Field(default_factory=datetime.utcnow)
    processed_at: Optional[datetime] = None
    updated_at: datetime = Field(default_factory=datetime.utcnow)

    model_config = {"from_attributes": True}


class WorkspaceMetricsHistory(BaseModel):
    """workspace_metrics_history table (016)."""

    id: UUID
    workspace_id: UUID
    recorded_at: datetime = Field(default_factory=datetime.utcnow)
    trigger_type: str = "event"
    document_count: int = 0
    chunk_count: int = 0
    entity_count: int = 0
    relationship_count: int = 0
    embedding_count: int = 0
    storage_bytes: int = 0

    model_config = {"from_attributes": True}


class AuditLog(BaseModel):
    """audit_logs table (012/001)."""

    id: UUID
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    tenant_id: str
    workspace_id: Optional[str] = None
    user_id: Optional[str] = None
    event_type: str
    event_category: str
    event_action: str
    resource_type: Optional[str] = None
    resource_id: Optional[str] = None
    result: str
    severity: str = "Medium"
    ip_address: Optional[str] = None
    user_agent: Optional[str] = None
    request_id: Optional[str] = None
    session_id: Optional[str] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)
    error_message: Optional[str] = None
    duration_ms: Optional[int] = None

    model_config = {"from_attributes": True}


class CostUsage(BaseModel):
    """cost_usage table (for /costs/history)."""

    id: UUID
    tenant_id: Optional[UUID] = None
    workspace_id: Optional[UUID] = None
    operation_type: str
    model: Optional[str] = None
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0.0
    recorded_at: datetime = Field(default_factory=datetime.utcnow)
    metadata: Optional[Dict[str, Any]] = None

    model_config = {"from_attributes": True}


class BudgetSettings(BaseModel):
    """budget_settings table (for /costs/budget)."""

    id: UUID
    tenant_id: UUID
    workspace_id: Optional[UUID] = None
    monthly_budget_usd: float = 100.0
    alert_threshold_percent: int = 80
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)

    model_config = {"from_attributes": True}
