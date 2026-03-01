# edgequake.pipeline.merger — Merge extracted entities/relationships into graph (1:1 with Rust merger)

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

from edgequake.storage.types import GraphEdge, GraphNode

from .extractor import ExtractedEntity, ExtractedRelationship, ExtractionResult
from .prompts.normalizer import normalize_entity_name as _normalize_for_merge

# Use pipeline normalizer for consistency with extraction (BR0008)
def _normalize_key(name: str) -> str:
    """Normalize for graph key: trim, upper, alphanumeric + space -> underscore (Rust merger)."""
    s = name.strip().upper()
    s = re.sub(r"[^\w\s]", "", s)
    return "_".join(s.split())


@dataclass
class MergerConfig:
    """Configuration for the merger (1:1 with Rust MergerConfig)."""

    max_description_length: int = 4096
    description_decay: float = 0.9
    min_importance: float = 0.1
    max_sources: int = 10
    use_llm_summarization: bool = True


@dataclass
class MergeStats:
    """Statistics from a merge operation (1:1 with Rust MergeStats)."""

    entities_created: int = 0
    entities_updated: int = 0
    relationships_created: int = 0
    relationships_updated: int = 0
    errors: int = 0

    def total_entities(self) -> int:
        return self.entities_created + self.entities_updated

    def total_relationships(self) -> int:
        return self.relationships_created + self.relationships_updated


def _truncate_description(desc: str, max_len: int) -> str:
    if len(desc) <= max_len:
        return desc
    return desc[: max_len - 3] + "..."


def _merge_descriptions(existing: str, new: str, max_length: int) -> str:
    if not existing:
        return _truncate_description(new, max_length)
    if not new or new in existing:
        return existing
    additions = [
        s.strip()
        for s in re.split(r"[.!?]", new)
        if s.strip() and s.strip() not in existing
    ]
    if not additions:
        return existing
    combined = existing + " " + " ".join(additions)
    return _truncate_description(combined, max_length)


class KnowledgeGraphMerger:
    """Merges extracted entities and relationships into the knowledge graph (1:1 with Rust)."""

    def __init__(
        self,
        config: MergerConfig,
        graph_storage: Any,
        vector_storage: Any,
        *,
        tenant_id: Optional[str] = None,
        workspace_id: Optional[str] = None,
        summarizer: Optional[Any] = None,
    ):
        self.config = config
        self.graph_storage = graph_storage
        self.vector_storage = vector_storage
        self.tenant_id = tenant_id
        self.workspace_id = workspace_id
        self.summarizer = summarizer

    def with_tenant_context(
        self, tenant_id: Optional[str], workspace_id: Optional[str]
    ) -> "KnowledgeGraphMerger":
        self.tenant_id = tenant_id
        self.workspace_id = workspace_id
        return self

    def with_summarizer(self, summarizer: Any) -> "KnowledgeGraphMerger":
        self.summarizer = summarizer
        return self

    async def merge(self, results: List[ExtractionResult]) -> MergeStats:
        stats = MergeStats()
        for result in results:
            for entity in result.entities:
                try:
                    created = await self._merge_entity(entity)
                    if created:
                        stats.entities_created += 1
                    else:
                        stats.entities_updated += 1
                except Exception:
                    stats.errors += 1
            for rel in result.relationships:
                try:
                    created = await self._merge_relationship(rel)
                    if created:
                        stats.relationships_created += 1
                    else:
                        stats.relationships_updated += 1
                except Exception:
                    stats.errors += 1
        return stats

    async def _merge_entity(self, entity: ExtractedEntity) -> bool:
        key = _normalize_for_merge(entity.name)
        if entity.embedding:
            meta: Dict[str, Any] = {
                "type": "entity",
                "entity_name": entity.name,
                "entity_type": entity.entity_type,
                "description": entity.description,
                "source_chunk_ids": entity.source_chunk_ids,
                "source_document_id": entity.source_document_id,
                "source_file_path": entity.source_file_path,
            }
            if self.tenant_id:
                meta["tenant_id"] = self.tenant_id
            if self.workspace_id:
                meta["workspace_id"] = self.workspace_id
            await self.vector_storage.upsert([(key, entity.embedding, meta)])

        existing = await self.graph_storage.get_node(key)
        if existing:
            self._update_entity_node(existing, entity)
            await self.graph_storage.upsert_node(existing.id, existing.properties)
            return False
        node = self._create_entity_node(entity)
        await self.graph_storage.upsert_node(node.id, node.properties)
        return True

    def _create_entity_node(self, entity: ExtractedEntity) -> GraphNode:
        key = _normalize_for_merge(entity.name)
        props: Dict[str, Any] = {
            "entity_type": entity.entity_type,
            "description": entity.description,
            "importance": entity.importance,
            "sources": entity.source_spans,
            "label": entity.name,
            "source_chunk_ids": entity.source_chunk_ids,
        }
        if entity.source_document_id:
            props["source_document_id"] = entity.source_document_id
        if entity.source_file_path:
            props["source_file_path"] = entity.source_file_path
        if self.tenant_id:
            props["tenant_id"] = self.tenant_id
        if self.workspace_id:
            props["workspace_id"] = self.workspace_id
        return GraphNode(id=key, properties=props)

    def _update_entity_node(self, node: GraphNode, entity: ExtractedEntity) -> None:
        props = node.properties
        existing_desc = props.get("description") or ""
        merged_desc = _merge_descriptions(
            existing_desc, entity.description, self.config.max_description_length
        )
        props["description"] = merged_desc
        existing_imp = props.get("importance", 0.5)
        props["importance"] = max(existing_imp, entity.importance)
        sources = list(props.get("sources") or [])
        for span in entity.source_spans:
            if span not in sources and len(sources) < self.config.max_sources:
                sources.append(span)
        props["sources"] = sources
        chunk_ids = list(props.get("source_chunk_ids") or [])
        for cid in entity.source_chunk_ids:
            if cid not in chunk_ids:
                chunk_ids.append(cid)
        props["source_chunk_ids"] = chunk_ids

    async def _merge_relationship(self, rel: ExtractedRelationship) -> bool:
        source_key = _normalize_for_merge(rel.source)
        target_key = _normalize_for_merge(rel.target)
        if source_key == target_key:
            return False
        if not source_key or not target_key:
            return False
        if rel.embedding:
            rel_id = f"{source_key}->{target_key}:{rel.relation_type}"
            meta: Dict[str, Any] = {
                "type": "relationship",
                "src_id": source_key,
                "tgt_id": target_key,
                "keywords": ", ".join(rel.keywords),
                "relation_type": rel.relation_type,
                "description": rel.description,
                "source_chunk_id": rel.source_chunk_id,
                "source_document_id": rel.source_document_id,
                "source_file_path": rel.source_file_path,
            }
            if self.tenant_id:
                meta["tenant_id"] = self.tenant_id
            if self.workspace_id:
                meta["workspace_id"] = self.workspace_id
            await self.vector_storage.upsert([(rel_id, rel.embedding, meta)])

        existing = await self.graph_storage.get_edge(source_key, target_key)
        if existing:
            self._update_relationship_edge(existing, rel)
            await self.graph_storage.upsert_edge(
                existing.source, existing.target, existing.properties
            )
            return False
        await self._ensure_node_exists(source_key, rel.source)
        await self._ensure_node_exists(target_key, rel.target)
        edge = self._create_relationship_edge(source_key, target_key, rel)
        await self.graph_storage.upsert_edge(
            edge.source, edge.target, edge.properties
        )
        return True

    def _create_relationship_edge(
        self, source_key: str, target_key: str, rel: ExtractedRelationship
    ) -> GraphEdge:
        props: Dict[str, Any] = {
            "relation_type": rel.relation_type,
            "description": rel.description,
            "weight": rel.weight,
            "keywords": rel.keywords[:5],
        }
        if rel.source_chunk_id:
            props["source_chunk_id"] = rel.source_chunk_id
        if rel.source_document_id:
            props["source_document_id"] = rel.source_document_id
        if rel.source_file_path:
            props["source_file_path"] = rel.source_file_path
        if self.tenant_id:
            props["tenant_id"] = self.tenant_id
        if self.workspace_id:
            props["workspace_id"] = self.workspace_id
        return GraphEdge(source=source_key, target=target_key, properties=props)

    def _update_relationship_edge(
        self, edge: GraphEdge, rel: ExtractedRelationship
    ) -> None:
        props = edge.properties
        existing_desc = props.get("description") or ""
        merged = _merge_descriptions(
            existing_desc, rel.description, self.config.max_description_length
        )
        props["description"] = merged
        existing_weight = props.get("weight", 0.5)
        props["weight"] = (existing_weight + rel.weight) / 2.0
        keywords = list(props.get("keywords") or [])
        for kw in rel.keywords:
            if kw not in keywords:
                keywords.append(kw)
        props["keywords"] = keywords[:5]
        edge.properties = props

    async def _ensure_node_exists(self, key: str, label: str) -> None:
        if await self.graph_storage.get_node(key) is None:
            props: Dict[str, Any] = {
                "entity_type": "UNKNOWN",
                "description": "",
                "label": label,
            }
            if self.tenant_id:
                props["tenant_id"] = self.tenant_id
            if self.workspace_id:
                props["workspace_id"] = self.workspace_id
            await self.graph_storage.upsert_node(key, props)
