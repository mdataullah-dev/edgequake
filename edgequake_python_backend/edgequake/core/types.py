# edgequake.core.types — Core DTOs (1:1 with Rust core types)

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional, Tuple


class DocumentStatus(str, Enum):
    """Document status (1:1 with Rust DocumentStatus)."""
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"


@dataclass
class InsertResult:
    """Result of document insertion (1:1 with Rust InsertResult)."""

    document_id: str
    success: bool
    chunks_created: int
    entities_extracted: int
    relationships_extracted: int
    processing_time_ms: int
    error: Optional[str] = None


@dataclass
class DocumentInfo:
    """Document metadata (1:1 with Rust DocumentInfo)."""
    id: str
    filename: Optional[str] = None
    status: DocumentStatus = DocumentStatus.PENDING
    chunk_count: int = 0
    entity_count: int = 0
    created_at: str = ""
    updated_at: Optional[str] = None


@dataclass
class GraphStats:
    """Graph statistics (1:1 with Rust GraphStats)."""
    node_count: int = 0
    edge_count: int = 0
    entity_type_count: int = 0
    relationship_type_count: int = 0
    top_entity_types: List[Tuple[str, int]] = field(default_factory=list)
    top_relationship_types: List[Tuple[str, int]] = field(default_factory=list)


@dataclass
class DocumentDeletionResult:
    """Result of document deletion with cascade (1:1 with Rust DocumentDeletionResult)."""
    document_id: str
    chunks_deleted: int = 0
    entities_removed: int = 0
    entities_updated: int = 0
    relationships_removed: int = 0
    relationships_updated: int = 0


@dataclass
class EntityDeletionResult:
    """Result of entity deletion (1:1 with Rust EntityDeletionResult)."""
    entity_name: str
    deleted: bool
    relationships_deleted: int = 0


@dataclass
class ContextEntity:
    """Entity in query context (1:1 with Rust ContextEntity)."""
    name: str
    entity_type: str
    description: str
    score: float = 0.0


@dataclass
class ContextRelationship:
    """Relationship in query context (1:1 with Rust ContextRelationship)."""
    source: str
    target: str
    relation_type: str
    description: str = ""
    score: float = 0.0


@dataclass
class QueryContext:
    """Retrieved context for a query (1:1 with Rust QueryContext in core types)."""
    entities: List["ContextEntity"] = field(default_factory=list)
    relationships: List["ContextRelationship"] = field(default_factory=list)
    chunks: List[Any] = field(default_factory=list)


def normalize_entity_name(name: str) -> str:
    """Normalize entity name for storage (1:1 with Rust GraphEntity::normalize_name)."""
    return name.strip().upper()
