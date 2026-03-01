# edgequake.storage.models.task — Task (1:1 with Rust tasks + 019/020/024)

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, Optional
from uuid import UUID

from pydantic import BaseModel, Field


class Task(BaseModel):
    """tasks table (track_id PK; circuit breaker and tenant/workspace)."""

    track_id: str
    task_type: str
    status: str
    tenant_id: Optional[UUID] = None
    workspace_id: Optional[UUID] = None
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    error_message: Optional[str] = None
    error: Optional[Dict[str, Any]] = None
    retry_count: int = 0
    max_retries: int = 3
    consecutive_timeout_failures: int = 0
    circuit_breaker_tripped: bool = False
    task_data: Dict[str, Any] = Field(default_factory=dict)
    metadata: Optional[Dict[str, Any]] = None
    progress: Optional[Dict[str, Any]] = None
    result: Optional[Dict[str, Any]] = None

    model_config = {"from_attributes": True}
