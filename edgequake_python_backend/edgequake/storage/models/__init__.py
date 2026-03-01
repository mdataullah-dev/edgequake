# edgequake.storage.models — Pydantic models for DB tables (1:1 with Rust schema)
#
# Use these for type-safe CRUD and API request/response validation.
# Tables are created by storage/migrations/001_full_schema.sql.

from .auth import ApiKey, RefreshToken, User
from .tenant import Membership, Tenant, Workspace
from .document import Chunk, Document
from .graph import Entity, Relationship
from .task import Task
from .conversation import Conversation, ConversationHistory, Folder, Message
from .support import (
    AuditLog,
    BudgetSettings,
    CostUsage,
    FailedChunk,
    PdfDocument,
    WorkspaceMetricsHistory,
)

__all__ = [
    "ApiKey",
    "AuditLog",
    "BudgetSettings",
    "Chunk",
    "Conversation",
    "ConversationHistory",
    "CostUsage",
    "Document",
    "Entity",
    "FailedChunk",
    "Folder",
    "Membership",
    "Message",
    "PdfDocument",
    "RefreshToken",
    "Relationship",
    "Task",
    "Tenant",
    "User",
    "Workspace",
    "WorkspaceMetricsHistory",
]
