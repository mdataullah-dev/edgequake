# edgequake.storage.models.document — Document, Chunk (1:1 with Rust documents/chunks)

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, Optional
from uuid import UUID

from pydantic import BaseModel, Field


class Document(BaseModel):
    """documents table (with status from 017)."""

    id: UUID
    tenant_id: Optional[UUID] = None
    workspace_id: Optional[UUID] = None
    title: str = "Untitled"
    content: str
    content_hash: Optional[str] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)
    file_path: Optional[str] = None
    file_size_bytes: Optional[int] = None
    content_type: Optional[str] = None
    status: str = "pending"
    track_id: Optional[str] = None
    error_message: Optional[str] = None
    processing_time_ms: Optional[int] = None
    chunk_count: int = 0
    entity_count: int = 0
    relationship_count: int = 0
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)

    model_config = {"from_attributes": True}


class Chunk(BaseModel):
    """chunks table."""

    id: UUID
    document_id: UUID
    tenant_id: Optional[UUID] = None
    workspace_id: Optional[UUID] = None
    content: str
    chunk_index: int
    start_offset: Optional[int] = None
    end_offset: Optional[int] = None
    token_count: Optional[int] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)
    created_at: datetime = Field(default_factory=datetime.utcnow)

    model_config = {"from_attributes": True}
