# edgequake.query.context — Query context (1:1 with Rust context.rs)

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


@dataclass
class RetrievedChunk:
    """A retrieved text chunk (1:1 with Rust RetrievedChunk)."""

    id: str
    content: str
    score: float
    document_id: Optional[str] = None
    token_count: int = 0
    start_line: Optional[int] = None
    end_line: Optional[int] = None
    chunk_index: Optional[int] = None

    @classmethod
    def new(cls, id: str, content: str, score: float) -> "RetrievedChunk":
        token_count = max(1, int(math.ceil(len(content) / 4.0)))
        return cls(id=id, content=content, score=score, token_count=token_count)

    def with_document_id(self, doc_id: str) -> "RetrievedChunk":
        self.document_id = doc_id
        return self

    def with_lines(self, start: int, end: int) -> "RetrievedChunk":
        self.start_line = start
        self.end_line = end
        return self

    def with_chunk_index(self, index: int) -> "RetrievedChunk":
        self.chunk_index = index
        return self


@dataclass
class RetrievedEntity:
    """A retrieved entity (1:1 with Rust RetrievedEntity)."""

    name: str
    entity_type: str
    description: str
    score: float = 0.0
    degree: int = 0
    source_chunk_ids: List[str] = field(default_factory=list)
    source_document_id: Optional[str] = None
    source_file_path: Optional[str] = None

    @classmethod
    def new(cls, name: str, entity_type: str, description: str) -> "RetrievedEntity":
        return cls(name=name, entity_type=entity_type, description=description)

    def with_degree(self, degree: int) -> "RetrievedEntity":
        self.degree = degree
        return self

    def with_score(self, score: float) -> "RetrievedEntity":
        self.score = score
        return self

    def with_source_chunk_ids(self, chunk_ids: List[str]) -> "RetrievedEntity":
        self.source_chunk_ids = chunk_ids
        return self

    def with_source_document_id(self, doc_id: str) -> "RetrievedEntity":
        self.source_document_id = doc_id
        return self

    def with_source_file_path(self, file_path: str) -> "RetrievedEntity":
        self.source_file_path = file_path
        return self


@dataclass
class RetrievedRelationship:
    """A retrieved relationship (1:1 with Rust RetrievedRelationship)."""

    source: str
    target: str
    relation_type: str
    description: str = ""
    score: float = 0.0
    source_chunk_id: Optional[str] = None
    source_document_id: Optional[str] = None
    source_file_path: Optional[str] = None

    @classmethod
    def new(cls, source: str, target: str, relation_type: str) -> "RetrievedRelationship":
        return cls(source=source, target=target, relation_type=relation_type)

    def with_description(self, desc: str) -> "RetrievedRelationship":
        self.description = desc
        return self

    def with_score(self, score: float) -> "RetrievedRelationship":
        self.score = score
        return self

    def with_source_chunk_id(self, chunk_id: str) -> "RetrievedRelationship":
        self.source_chunk_id = chunk_id
        return self

    def with_source_document_id(self, doc_id: str) -> "RetrievedRelationship":
        self.source_document_id = doc_id
        return self

    def with_source_file_path(self, file_path: str) -> "RetrievedRelationship":
        self.source_file_path = file_path
        return self


@dataclass
class QueryContext:
    """Context assembled for answering a query (1:1 with Rust QueryContext)."""

    chunks: List[RetrievedChunk] = field(default_factory=list)
    entities: List[RetrievedEntity] = field(default_factory=list)
    relationships: List[RetrievedRelationship] = field(default_factory=list)
    token_count: int = 0
    is_truncated: bool = False
    metadata: Dict[str, Any] = field(default_factory=dict)

    @classmethod
    def new(cls) -> "QueryContext":
        return cls()

    def add_chunk(self, chunk: RetrievedChunk) -> None:
        self.token_count += chunk.token_count or max(1, (len(chunk.content) + 3) // 4)
        self.chunks.append(chunk)

    def add_entity(self, entity: RetrievedEntity) -> None:
        self.entities.append(entity)

    def add_relationship(self, rel: RetrievedRelationship) -> None:
        self.relationships.append(rel)

    def to_context_string(self) -> str:
        parts = []
        if self.entities:
            parts.append("### Knowledge Graph Data (Entities)\n\n")
            for e in self.entities:
                deg = f" [connections: {e.degree}]" if e.degree else ""
                parts.append(f"- **{e.name}** ({e.entity_type}){deg}: {e.description}\n")
            parts.append("\n")
        if self.relationships:
            parts.append("### Knowledge Graph Data (Relationships)\n\n")
            for r in self.relationships:
                if not r.description:
                    parts.append(f"- {r.source} --[{r.relation_type}]--> {r.target}\n")
                else:
                    parts.append(f"- {r.source} --[{r.relation_type}]--> {r.target}: {r.description}\n")
            parts.append("\n")
        if self.chunks:
            parts.append("### Document Chunks\n\n")
            for i, c in enumerate(self.chunks):
                parts.append(f"[{i + 1}] (score: {c.score:.3f})\n{c.content}\n\n")
        return "".join(parts)

    def is_empty(self) -> bool:
        return not self.chunks and not self.entities and not self.relationships
