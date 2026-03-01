# edgequake.query.strategies — Query strategies per mode (1:1 with Rust strategies.rs)

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, List, Protocol, Set, runtime_checkable

from edgequake.storage.types import VectorSearchResult

from .context import (
    QueryContext,
    RetrievedChunk,
    RetrievedEntity,
    RetrievedRelationship,
)
from .modes import QueryMode
from .vector_filter import VectorType, filter_by_type


def _normalize_entity_name(name: str) -> str:
    """Normalize for lookup (Rust strategies: trim, upper, replace - _ with space)."""
    return name.strip().upper().replace("-", " ").replace("_", " ")


@dataclass
class StrategyConfig:
    """Configuration for query strategies (1:1 with Rust StrategyConfig)."""

    max_chunks: int = 20
    max_entities: int = 60
    max_relationships_per_entity: int = 5
    graph_depth: int = 2
    min_score: float = 0.1
    vector_weight: float = 0.5
    graph_weight: float = 0.5


@runtime_checkable
class QueryStrategy(Protocol):
    """Protocol for query strategies (1:1 with Rust QueryStrategy)."""

    async def execute(
        self,
        query: str,
        query_embedding: List[float],
        config: StrategyConfig,
    ) -> QueryContext: ...
    def mode(self) -> QueryMode: ...


class NaiveStrategy:
    """Naive strategy: vector similarity only (1:1 with Rust NaiveStrategy)."""

    def __init__(self, vector_storage: Any):
        self._vector_storage = vector_storage

    async def execute(
        self,
        _query: str,
        query_embedding: List[float],
        config: StrategyConfig,
    ) -> QueryContext:
        ctx = QueryContext.new()
        results = await self._vector_storage.query(
            query_embedding, config.max_chunks, None
        )
        for r in results:
            if r.score >= config.min_score:
                content = (r.metadata.get("content") or "").strip()
                chunk = RetrievedChunk.new(r.id, content, r.score)
                ctx.add_chunk(chunk)
        return ctx

    def mode(self) -> QueryMode:
        return QueryMode.NAIVE


class LocalStrategy:
    """Local strategy: entity-centric with neighborhood (1:1 with Rust LocalStrategy)."""

    def __init__(self, vector_storage: Any, graph_storage: Any):
        self._vector_storage = vector_storage
        self._graph_storage = graph_storage

    async def execute(
        self,
        _query: str,
        query_embedding: List[float],
        config: StrategyConfig,
    ) -> QueryContext:
        ctx = QueryContext.new()
        results = await self._vector_storage.query(
            query_embedding, config.max_entities * 2, None
        )
        entity_results = filter_by_type(results, VectorType.ENTITY)
        entity_ids: Set[str] = set()
        for r in entity_results[: config.max_entities]:
            if r.score >= config.min_score:
                name = (r.metadata.get("entity_name") or "").strip()
                if name:
                    entity_ids.add(_normalize_entity_name(name))
        for eid in entity_ids:
            node = await self._graph_storage.get_node(eid)
            if not node:
                continue
            props = node.properties
            entity_type = (props.get("entity_type") or "UNKNOWN").strip()
            description = (props.get("description") or "").strip()
            degree = await self._graph_storage.node_degree(eid)
            ent = RetrievedEntity.new(node.id, entity_type, description).with_degree(degree)
            ctx.add_entity(ent)
            edges = await self._graph_storage.get_node_edges(eid)
            for edge in edges[: config.max_relationships_per_entity]:
                rel_type = (edge.properties.get("relation_type") or "RELATED_TO").strip()
                desc = (edge.properties.get("description") or "").strip()
                rel = RetrievedRelationship.new(
                    edge.source, edge.target, rel_type
                ).with_description(desc)
                ctx.add_relationship(rel)
        return ctx

    def mode(self) -> QueryMode:
        return QueryMode.LOCAL


class GlobalStrategy:
    """Global strategy: relationship-focused (1:1 with Rust GlobalStrategy)."""

    def __init__(self, vector_storage: Any, graph_storage: Any):
        self._vector_storage = vector_storage
        self._graph_storage = graph_storage

    async def execute(
        self,
        _query: str,
        query_embedding: List[float],
        config: StrategyConfig,
    ) -> QueryContext:
        ctx = QueryContext.new()
        results = await self._vector_storage.query(
            query_embedding, config.max_entities * 3, None
        )
        rel_results = filter_by_type(results, VectorType.RELATIONSHIP)
        seen_rels: Set[str] = set()
        entity_ids: Set[str] = set()
        for r in rel_results[: config.max_entities * 2]:
            if r.score >= config.min_score:
                src = (r.metadata.get("src_id") or "").strip()
                tgt = (r.metadata.get("tgt_id") or "").strip()
                rel_type = (r.metadata.get("relation_type") or "RELATED_TO").strip()
                if src and tgt:
                    key = f"{src}->{tgt}:{rel_type}"
                    if key not in seen_rels:
                        seen_rels.add(key)
                        desc = (r.metadata.get("description") or "").strip()
                        rel = RetrievedRelationship.new(src, tgt, rel_type).with_description(desc)
                        ctx.add_relationship(rel)
                        entity_ids.add(src)
                        entity_ids.add(tgt)
        for eid in list(entity_ids)[: config.max_entities]:
            node = await self._graph_storage.get_node(eid)
            if not node:
                continue
            props = node.properties
            entity_type = (props.get("entity_type") or "UNKNOWN").strip()
            description = (props.get("description") or "").strip()
            degree = await self._graph_storage.node_degree(eid)
            ent = RetrievedEntity.new(node.id, entity_type, description).with_degree(degree)
            ctx.add_entity(ent)
        return ctx

    def mode(self) -> QueryMode:
        return QueryMode.GLOBAL


class HybridStrategy:
    """Hybrid strategy: local + global (1:1 with Rust HybridStrategy)."""

    def __init__(self, vector_storage: Any, graph_storage: Any):
        self._local = LocalStrategy(vector_storage, graph_storage)
        self._global = GlobalStrategy(vector_storage, graph_storage)

    async def execute(
        self,
        query: str,
        query_embedding: List[float],
        config: StrategyConfig,
    ) -> QueryContext:
        local_cfg = StrategyConfig(
            max_chunks=config.max_chunks // 2,
            max_entities=config.max_entities // 2,
            max_relationships_per_entity=config.max_relationships_per_entity,
            graph_depth=config.graph_depth,
            min_score=config.min_score,
            vector_weight=config.vector_weight,
            graph_weight=config.graph_weight,
        )
        global_cfg = StrategyConfig(
            max_chunks=config.max_chunks,
            max_entities=config.max_entities // 2,
            max_relationships_per_entity=config.max_relationships_per_entity,
            graph_depth=config.graph_depth,
            min_score=config.min_score,
            vector_weight=config.vector_weight,
            graph_weight=config.graph_weight,
        )
        local_ctx = await self._local.execute(query, query_embedding, local_cfg)
        global_ctx = await self._global.execute(query, query_embedding, global_cfg)
        merged = QueryContext.new()
        for c in local_ctx.chunks:
            merged.add_chunk(c)
        seen_ent: Set[str] = set()
        for e in local_ctx.entities + global_ctx.entities:
            if e.name not in seen_ent:
                seen_ent.add(e.name)
                merged.add_entity(e)
        seen_rel: Set[str] = set()
        for r in local_ctx.relationships + global_ctx.relationships:
            key = f"{r.source}->{r.target}:{r.relation_type}"
            if key not in seen_rel:
                seen_rel.add(key)
                merged.add_relationship(r)
        return merged

    def mode(self) -> QueryMode:
        return QueryMode.HYBRID


class MixStrategy:
    """Mix strategy: weighted naive + graph (1:1 with Rust MixStrategy)."""

    def __init__(self, vector_storage: Any, graph_storage: Any):
        self._naive = NaiveStrategy(vector_storage)
        self._hybrid = HybridStrategy(vector_storage, graph_storage)

    async def execute(
        self,
        query: str,
        query_embedding: List[float],
        config: StrategyConfig,
    ) -> QueryContext:
        vector_count = max(1, int(math.ceil(config.max_chunks * config.vector_weight)))
        graph_count = max(1, int(math.ceil(config.max_entities * config.graph_weight)))
        naive_cfg = StrategyConfig(
            max_chunks=vector_count,
            max_entities=config.max_entities,
            max_relationships_per_entity=config.max_relationships_per_entity,
            graph_depth=config.graph_depth,
            min_score=config.min_score,
            vector_weight=config.vector_weight,
            graph_weight=config.graph_weight,
        )
        hybrid_cfg = StrategyConfig(
            max_chunks=0,
            max_entities=graph_count,
            max_relationships_per_entity=config.max_relationships_per_entity,
            graph_depth=config.graph_depth,
            min_score=config.min_score,
            vector_weight=config.vector_weight,
            graph_weight=config.graph_weight,
        )
        naive_ctx = await self._naive.execute(query, query_embedding, naive_cfg)
        hybrid_ctx = await self._hybrid.execute(query, query_embedding, hybrid_cfg)
        merged = QueryContext.new()
        for c in naive_ctx.chunks + hybrid_ctx.chunks:
            merged.add_chunk(c)
        for e in hybrid_ctx.entities:
            merged.add_entity(e)
        for r in hybrid_ctx.relationships:
            merged.add_relationship(r)
        return merged

    def mode(self) -> QueryMode:
        return QueryMode.MIX


def create_strategy(
    mode: QueryMode,
    vector_storage: Any,
    graph_storage: Any,
) -> QueryStrategy:
    """Create a strategy for the given mode (1:1 with Rust create_strategy)."""
    if mode == QueryMode.NAIVE:
        return NaiveStrategy(vector_storage)
    if mode == QueryMode.LOCAL:
        return LocalStrategy(vector_storage, graph_storage)
    if mode == QueryMode.GLOBAL:
        return GlobalStrategy(vector_storage, graph_storage)
    if mode == QueryMode.HYBRID:
        return HybridStrategy(vector_storage, graph_storage)
    if mode == QueryMode.MIX:
        return MixStrategy(vector_storage, graph_storage)
    return HybridStrategy(vector_storage, graph_storage)
