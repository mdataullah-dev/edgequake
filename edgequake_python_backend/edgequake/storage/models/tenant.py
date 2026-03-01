# edgequake.storage.models.tenant — Tenant, Workspace, Membership (1:1 with Rust 001/008)

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, Optional
from uuid import UUID

from pydantic import BaseModel, Field


class Tenant(BaseModel):
    """tenants table."""

    tenant_id: UUID
    name: str
    slug: Optional[str] = None
    description: Optional[str] = None
    plan: str = "free"
    max_workspaces: int = 5
    max_users: int = 10
    settings: Dict[str, Any] = Field(default_factory=dict)
    metadata: Dict[str, Any] = Field(default_factory=dict)
    is_active: bool = True
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)

    model_config = {"from_attributes": True}


class Workspace(BaseModel):
    """workspaces table."""

    workspace_id: UUID
    tenant_id: UUID
    name: str
    slug: Optional[str] = None
    description: Optional[str] = None
    settings: Dict[str, Any] = Field(default_factory=dict)
    metadata: Dict[str, Any] = Field(default_factory=dict)
    is_active: bool = True
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)

    model_config = {"from_attributes": True}


class Membership(BaseModel):
    """memberships table (user-tenant-workspace)."""

    membership_id: UUID
    tenant_id: UUID
    workspace_id: Optional[UUID] = None
    user_id: UUID
    role: str = "member"
    is_active: bool = True
    joined_at: datetime = Field(default_factory=datetime.utcnow)
    metadata: Optional[Dict[str, Any]] = None

    model_config = {"from_attributes": True}
