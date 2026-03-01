# edgequake.storage.models.auth — User, ApiKey, RefreshToken (1:1 with Rust 007_add_auth_tables)

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional
from uuid import UUID

from pydantic import BaseModel, Field


class User(BaseModel):
    """users table (tenant-scoped)."""

    user_id: UUID
    tenant_id: UUID
    email: Optional[str] = None
    username: Optional[str] = None
    display_name: Optional[str] = None
    password_hash: Optional[str] = None
    role: str = "user"
    is_active: bool = True
    failed_login_attempts: int = 0
    locked_until: Optional[datetime] = None
    last_login_at: Optional[datetime] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)

    model_config = {"from_attributes": True}


class ApiKey(BaseModel):
    """api_keys table."""

    key_id: UUID
    user_id: UUID
    key_hash: str
    key_prefix: str
    name: Optional[str] = None
    scopes: Optional[List[str]] = None
    rate_limit_tier: Optional[str] = None
    is_active: bool = True
    created_at: Optional[datetime] = None
    last_used_at: Optional[datetime] = None
    expires_at: Optional[datetime] = None
    metadata: Optional[Dict[str, Any]] = None

    model_config = {"from_attributes": True}


class RefreshToken(BaseModel):
    """refresh_tokens table."""

    token_id: UUID
    user_id: UUID
    token_hash: str
    expires_at: datetime
    revoked: bool = False
    revoked_at: Optional[datetime] = None
    created_at: Optional[datetime] = None
    user_agent: Optional[str] = None
    ip_address: Optional[str] = None

    model_config = {"from_attributes": True}
