# edgequake.storage.models.graph — Entity, Relationship (1:1 with Rust entities/relationships)

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional
from uuid import UUID

from pydantic import BaseModel, Field


class Entity(BaseModel):
    """entities table (knowledge graph nodes)."""

    id: UUID
    tenant_id: Optional[UUID] = None
    workspace_id: Optional[UUID] = None
    name: str
    entity_type: str
    description: Optional[str] = None
    source_ids: Optional[List[UUID]] = None
    is_manual: bool = False
    manual_created_at: Optional[datetime] = None
    manual_created_by: Optional[str] = None
    last_manual_edit_at: Optional[datetime] = None
    last_manual_edit_by: Optional[str] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)

    model_config = {"from_attributes": True}


class Relationship(BaseModel):
    """relationships table (knowledge graph edges)."""

    id: UUID
    source_id: UUID
    target_id: UUID
    tenant_id: Optional[UUID] = None
    workspace_id: Optional[UUID] = None
    relation_type: str
    description: Optional[str] = None
    weight: float = 1.0
    keywords: Optional[List[str]] = None
    source_chunk_ids: Optional[List[UUID]] = None
    is_manual: bool = False
    manual_created_at: Optional[datetime] = None
    manual_created_by: Optional[str] = None
    last_manual_edit_at: Optional[datetime] = None
    last_manual_edit_by: Optional[str] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)

    model_config = {"from_attributes": True}
