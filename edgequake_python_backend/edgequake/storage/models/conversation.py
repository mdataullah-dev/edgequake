# edgequake.storage.models.conversation — Folder, Conversation, Message, ConversationHistory

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, Optional
from uuid import UUID

from pydantic import BaseModel, Field


class Folder(BaseModel):
    """folders table."""

    folder_id: UUID
    tenant_id: UUID
    workspace_id: Optional[UUID] = None
    user_id: UUID
    name: str
    parent_id: Optional[UUID] = None
    position: int = 0
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)

    model_config = {"from_attributes": True}


class Conversation(BaseModel):
    """conversations table."""

    conversation_id: UUID
    tenant_id: UUID
    workspace_id: Optional[UUID] = None
    user_id: UUID
    title: str = "New Conversation"
    mode: str = "hybrid"
    is_pinned: bool = False
    is_archived: bool = False
    folder_id: Optional[UUID] = None
    share_id: Optional[str] = None
    meta: Dict[str, Any] = Field(default_factory=dict)
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)

    model_config = {"from_attributes": True}


class Message(BaseModel):
    """messages table."""

    message_id: UUID
    conversation_id: UUID
    parent_id: Optional[UUID] = None
    role: str
    content: str
    mode: Optional[str] = None
    tokens_used: Optional[int] = None
    duration_ms: Optional[int] = None
    thinking_time_ms: Optional[int] = None
    context: Optional[Dict[str, Any]] = None
    is_error: bool = False
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)

    model_config = {"from_attributes": True}


class ConversationHistory(BaseModel):
    """conversation_history table (legacy)."""

    id: UUID
    conversation_id: UUID
    message_index: int
    role: str
    content: str
    metadata: Optional[Dict[str, Any]] = None
    tenant_id: Optional[UUID] = None
    workspace_id: Optional[UUID] = None
    created_at: datetime = Field(default_factory=datetime.utcnow)

    model_config = {"from_attributes": True}
