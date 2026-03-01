# edgequake.core.orchestrator — Central RAG coordination (1:1 with Rust orchestrator)

from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional

from edgequake.llm.traits import EmbeddingProvider, LLMProvider
from edgequake.pipeline import (
    ChunkerConfig,
    GleaningConfig,
    GleaningExtractor,
    KnowledgeGraphMerger,
    LLMExtractor,
    MergerConfig,
    Pipeline,
    PipelineConfig,
    ProcessingResult,
    SOTAExtractor,
)
from edgequake.query import (
    QueryEngine,
    QueryEngineConfig,
    QueryMode,
    QueryRequest,
    QueryResponse,
)
from edgequake.storage.traits import GraphStorage, KVStorage, VectorStorage

from .types import (
    ContextEntity,
    ContextRelationship,
    DocumentDeletionResult,
    DocumentInfo,
    DocumentStatus,
    EntityDeletionResult,
    GraphStats,
    InsertResult,
    QueryContext,
    normalize_entity_name,
)


class LogLevel(str, Enum):
    """Log level (1:1 with Rust LogLevel)."""
    DEBUG = "Debug"
    INFO = "Info"
    WARN = "Warn"
    ERROR = "Error"


class StorageBackend(str, Enum):
    """Storage backend type (1:1 with Rust StorageBackend)."""
    MEMORY = "Memory"
    POSTGRES = "Postgres"
    SURREALDB = "SurrealDB"


@dataclass
class StorageConfig:
    """Storage backend configuration (1:1 with Rust orchestrator StorageConfig)."""
    backend: StorageBackend = StorageBackend.MEMORY
    postgres_connection_string: Optional[str] = None
    options: Dict[str, str] = field(default_factory=dict)


@dataclass
class EdgeQuakeConfig:
    """Orchestrator configuration (1:1 with Rust EdgeQuakeConfig)."""

    working_dir: str = "./edgequake_data"
    namespace: str = "default"
    tenant_id: Optional[str] = None
    workspace_id: Optional[str] = None
    llm_model_name: str = "gpt-4.1-nano"
    response_model_name: Optional[str] = None
    embedding_model_name: str = "text-embedding-3-small"
    embedding_dim: int = 1536
    max_token_for_text_unit: int = 100_000
    max_token_for_global_context: int = 100_000
    max_token_for_local_context: int = 100_000
    chunk_token_size: int = 1200
    chunk_overlap_token_size: int = 100
    log_level: LogLevel = LogLevel.INFO
    storage: StorageConfig = field(default_factory=StorageConfig)
    enable_cache: bool = True
    entity_types: List[str] = field(
        default_factory=lambda: [
            "PERSON",
            "ORGANIZATION",
            "LOCATION",
            "CONCEPT",
            "EVENT",
        ]
    )
    summary_language: str = "English"
    enable_gleaning: bool = True
    max_gleaning: int = 1
    use_llm_summarization: bool = True

    def with_working_dir(self, dir: str) -> "EdgeQuakeConfig":
        self.working_dir = dir
        return self

    def with_namespace(self, ns: str) -> "EdgeQuakeConfig":
        self.namespace = ns
        return self

    def with_llm_model(self, model: str) -> "EdgeQuakeConfig":
        self.llm_model_name = model
        return self

    def with_embedding_model(self, model: str, dim: int) -> "EdgeQuakeConfig":
        self.embedding_model_name = model
        self.embedding_dim = dim
        return self

    def with_storage(self, storage: StorageConfig) -> "EdgeQuakeConfig":
        self.storage = storage
        return self

    def with_postgres(self, connection_string: str) -> "EdgeQuakeConfig":
        self.storage = StorageConfig(
            backend=StorageBackend.POSTGRES,
            postgres_connection_string=connection_string,
        )
        return self

    def with_entity_types(self, types: List[str]) -> "EdgeQuakeConfig":
        self.entity_types = types
        return self

    def with_chunk_config(self, size: int, overlap: int) -> "EdgeQuakeConfig":
        self.chunk_token_size = size
        self.chunk_overlap_token_size = overlap
        return self

    def with_gleaning(self, enabled: bool, max_iterations: int) -> "EdgeQuakeConfig":
        self.enable_gleaning = enabled
        self.max_gleaning = max_iterations
        return self

    @property
    def chunk_size(self) -> int:
        return self.chunk_token_size

    @property
    def chunk_overlap(self) -> int:
        return self.chunk_overlap_token_size


def _calculate_adaptive_chunk_size(document_size_bytes: int) -> int:
    """Adaptive chunk size (1:1 with Rust calculate_adaptive_chunk_size)."""
    if document_size_bytes > 100_000:
        return 600
    if document_size_bytes > 50_000:
        return 800
    return 1200


MAX_DOCUMENT_SIZE_BYTES = 10 * 1024 * 1024  # 10MB (1:1 with Rust)


class EdgeQuake:
    """Orchestrator: insert, query, delete (1:1 with Rust EdgeQuake)."""

    def __init__(
        self,
        config: EdgeQuakeConfig,
        *,
        kv_storage: KVStorage,
        vector_storage: VectorStorage,
        graph_storage: GraphStorage,
        llm_provider: LLMProvider,
        embedding_provider: EmbeddingProvider,
    ):
        self._config = config
        self._kv = kv_storage
        self._vector = vector_storage
        self._graph = graph_storage
        self._llm = llm_provider
        self._embedding = embedding_provider
        self._initialized = True
        # Query engine built once (uses same providers/storage)
        self._query_engine = QueryEngine(
            QueryEngineConfig(default_mode=QueryMode.HYBRID),
            vector_storage=vector_storage,
            graph_storage=graph_storage,
            embedding_provider=embedding_provider,
            llm_provider=llm_provider,
        )

    def config(self) -> EdgeQuakeConfig:
        return self._config

    def namespace(self) -> str:
        return self._config.namespace

    def _build_pipeline(self, chunk_size: int, chunk_overlap: int) -> Pipeline:
        """Build pipeline with optional gleaning (1:1 with Rust initialize/insert pipeline)."""
        pipeline_config = PipelineConfig(
            chunker=ChunkerConfig(chunk_size=chunk_size, chunk_overlap=chunk_overlap),
            enable_entity_extraction=True,
            enable_relationship_extraction=True,
            enable_chunk_embeddings=True,
            enable_entity_embeddings=True,
            enable_relationship_embeddings=True,
        )
        base_extractor = SOTAExtractor(self._llm, entity_types=self._config.entity_types)
        if self._config.enable_gleaning and self._config.max_gleaning > 0:
            extractor = GleaningExtractor(
                self._llm, base_extractor
            ).with_config(
                GleaningConfig(max_gleaning=self._config.max_gleaning, always_glean=False)
            )
        else:
            extractor = base_extractor
        return Pipeline(
            config=pipeline_config,
            extractor=extractor,
            embedding_provider=self._embedding,
        )

    def _build_merger(self) -> KnowledgeGraphMerger:
        merger_config = MergerConfig(use_llm_summarization=self._config.use_llm_summarization)
        return KnowledgeGraphMerger(
            merger_config,
            self._graph,
            self._vector,
            tenant_id=self._config.tenant_id,
            workspace_id=self._config.workspace_id,
        )

    async def insert(
        self,
        content: str,
        document_id: Optional[str] = None,
    ) -> InsertResult:
        """Ingest document: validate -> pipeline -> merge -> store (1:1 with Rust insert)."""
        doc_id = document_id or str(uuid.uuid4())
        start_ms = int(time.time() * 1000)
        content_trimmed = content.strip()
        if not content_trimmed:
            return InsertResult(
                document_id=doc_id,
                success=True,
                chunks_created=0,
                entities_extracted=0,
                relationships_extracted=0,
                processing_time_ms=int(time.time() * 1000) - start_ms,
            )
        if len(content) > MAX_DOCUMENT_SIZE_BYTES:
            size_mb = len(content) / (1024.0 * 1024.0)
            raise ValueError(
                f"Document too large: {size_mb:.2f}MB. Maximum allowed: {MAX_DOCUMENT_SIZE_BYTES // (1024*1024)}MB."
            )
        adaptive_chunk_size = _calculate_adaptive_chunk_size(len(content))
        adaptive_overlap = int(adaptive_chunk_size * 0.083)
        pipeline = self._build_pipeline(adaptive_chunk_size, adaptive_overlap)
        merger = self._build_merger()
        try:
            result: ProcessingResult = await pipeline.process(doc_id, content)
            merge_stats = await merger.merge(result.extractions)
            for chunk in result.chunks:
                if chunk.embedding:
                    meta: Dict[str, Any] = {
                        "type": "chunk",
                        "document_id": doc_id,
                        "index": chunk.index,
                        "content": chunk.content,
                    }
                    if self._config.tenant_id:
                        meta["tenant_id"] = self._config.tenant_id
                    if self._config.workspace_id:
                        meta["workspace_id"] = self._config.workspace_id
                    await self._vector.upsert([(chunk.id, chunk.embedding, meta)])
            chunk_entries = [(f"{doc_id}-chunk-{i}", {"chunk_id": c.id}) for i, c in enumerate(result.chunks)]
            await self._kv.upsert(
                chunk_entries
                + [
                    (
                        f"doc:{doc_id}",
                        {
                            "document_id": doc_id,
                            "status": "completed",
                            "chunk_count": len(result.chunks),
                            "entity_count": merge_stats.total_entities(),
                            "relationship_count": merge_stats.total_relationships(),
                        },
                    ),
                ]
            )
            return InsertResult(
                document_id=doc_id,
                success=True,
                chunks_created=len(result.chunks),
                entities_extracted=merge_stats.total_entities(),
                relationships_extracted=merge_stats.total_relationships(),
                processing_time_ms=int(time.time() * 1000) - start_ms,
            )
        except Exception as e:
            return InsertResult(
                document_id=doc_id,
                success=False,
                chunks_created=0,
                entities_extracted=0,
                relationships_extracted=0,
                processing_time_ms=int(time.time() * 1000) - start_ms,
                error=str(e),
            )

    async def query(
        self,
        query: str,
        mode: Optional[str] = None,
        context_only: bool = False,
    ) -> QueryResponse:
        """Execute RAG query (1:1 with Rust query). Injects tenant/workspace from config."""
        qmode = QueryMode.parse(mode or "hybrid") if mode else QueryMode.HYBRID
        if qmode is None:
            qmode = QueryMode.HYBRID
        req = QueryRequest(
            query=query,
            mode=qmode,
            context_only=context_only,
            tenant_id=self._config.tenant_id,
            workspace_id=self._config.workspace_id,
        )
        return await self._query_engine.execute(req)
    async def delete_document(self, document_id: str) -> DocumentDeletionResult:
        """Delete document and cascade (1:1 with Rust delete_document)."""
        result = DocumentDeletionResult(document_id=document_id)
        chunk_prefix = f"{document_id}-chunk-"
        keys = await self._kv.keys()
        chunk_keys = [k for k in keys if k.startswith(chunk_prefix)]
        result.chunks_deleted = len(chunk_keys)
        all_nodes = await self._graph.get_all_nodes()
        for node in all_nodes:
            source_id = (node.properties or {}).get("source_id")
            if isinstance(source_id, str):
                sources = source_id.split("|")
                remaining = [s for s in sources if not s.startswith(chunk_prefix) and not s.startswith(document_id)]
                if not remaining:
                    edges = await self._graph.get_node_edges(node.id)
                    for edge in edges:
                        await self._graph.delete_edge(edge.source, edge.target)
                        result.relationships_removed += 1
                    await self._graph.delete_node(node.id)
                    await self._vector.delete_entity(node.id)
                    result.entities_removed += 1
                elif len(remaining) < len(sources):
                    props = dict(node.properties or {})
                    props["source_id"] = "|".join(remaining)
                    await self._graph.upsert_node(node.id, props)
                    result.entities_updated += 1
        all_edges = await self._graph.get_all_edges()
        for edge in all_edges:
            source_id = (edge.properties or {}).get("source_id")
            if isinstance(source_id, str):
                sources = source_id.split("|")
                remaining = [s for s in sources if not s.startswith(chunk_prefix) and not s.startswith(document_id)]
                if not remaining:
                    await self._graph.delete_edge(edge.source, edge.target)
                    result.relationships_removed += 1
                elif len(remaining) < len(sources):
                    props = dict(edge.properties or {})
                    props["source_id"] = "|".join(remaining)
                    await self._graph.upsert_edge(edge.source, edge.target, props)
                    result.relationships_updated += 1
        to_delete = list(chunk_keys)
        if f"doc:{document_id}" in keys:
            to_delete.append(f"doc:{document_id}")
        if f"{document_id}-metadata" in keys:
            to_delete.append(f"{document_id}-metadata")
        if f"{document_id}-content" in keys:
            to_delete.append(f"{document_id}-content")
        if to_delete:
            await self._kv.delete(to_delete)
        return result

    async def analyze_deletion_impact(self, document_id: str) -> DocumentDeletionResult:
        """Preview deletion impact (1:1 with Rust analyze_deletion_impact)."""
        result = DocumentDeletionResult(document_id=document_id)
        chunk_prefix = f"{document_id}-chunk-"
        keys = await self._kv.keys()
        result.chunks_deleted = sum(1 for k in keys if k.startswith(chunk_prefix))
        all_nodes = await self._graph.get_all_nodes()
        for node in all_nodes:
            source_id = (node.properties or {}).get("source_id")
            if isinstance(source_id, str):
                sources = source_id.split("|")
                remaining = sum(1 for s in sources if not s.startswith(chunk_prefix) and not s.startswith(document_id))
                if remaining == 0:
                    result.entities_removed += 1
                elif remaining < len(sources):
                    result.entities_updated += 1
        all_edges = await self._graph.get_all_edges()
        for edge in all_edges:
            source_id = (edge.properties or {}).get("source_id")
            if isinstance(source_id, str):
                sources = source_id.split("|")
                remaining = sum(1 for s in sources if not s.startswith(chunk_prefix) and not s.startswith(document_id))
                if remaining == 0:
                    result.relationships_removed += 1
                elif remaining < len(sources):
                    result.relationships_updated += 1
        return result

    async def delete_entity(self, entity_name: str) -> EntityDeletionResult:
        """Delete entity and its relationships (1:1 with Rust delete_entity)."""
        name = normalize_entity_name(entity_name)
        rels = 0
        for edge in await self._graph.get_node_edges(name):
            await self._graph.delete_edge(edge.source, edge.target)
            rels += 1
        await self._graph.delete_node(name)
        await self._vector.delete_entity(name)
        return EntityDeletionResult(entity_name=name, deleted=True, relationships_deleted=rels)

    async def get_graph_stats(self) -> GraphStats:
        """Graph statistics (1:1 with Rust get_graph_stats)."""
        return GraphStats(
            node_count=await self._graph.node_count(),
            edge_count=await self._graph.edge_count(),
        )

    async def get_document(self, document_id: str) -> Optional[DocumentInfo]:
        """Get document info (1:1 with Rust get_document). TODO: load from KV."""
        data = await self._kv.get_by_id(f"doc:{document_id}")
        if not data:
            return None
        return DocumentInfo(
            id=data.get("document_id", document_id),
            status=DocumentStatus.COMPLETED if data.get("status") == "completed" else DocumentStatus.PENDING,
            chunk_count=data.get("chunk_count", 0),
            entity_count=data.get("entity_count", 0),
        )

    async def list_documents(self) -> List[DocumentInfo]:
        """List documents (1:1 with Rust list_documents)."""
        keys = await self._kv.keys()
        doc_keys = [k for k in keys if k.startswith("doc:")]
        out = []
        for k in doc_keys[:500]:
            doc_id = k[4:] if k.startswith("doc:") else k
            info = await self.get_document(doc_id)
            if info:
                out.append(info)
        return out

    async def search_entities(self, query: str, limit: int) -> List[ContextEntity]:
        """Search entities by vector similarity (1:1 with Rust search_entities)."""
        emb = (await self._embedding.embed([query]))[0]
        results = await self._vector.query(emb, limit, None)
        entities = []
        for r in results:
            node = await self._graph.get_node(r.id)
            if node:
                props = node.properties or {}
                entities.append(ContextEntity(
                    name=props.get("name", r.id),
                    entity_type=props.get("entity_type", "UNKNOWN"),
                    description=props.get("description", ""),
                    score=r.score,
                ))
        return entities

    async def get_entity_graph(
        self,
        entity_name: str,
        _max_depth: int = 1,
        _max_nodes: int = 100,
    ) -> QueryContext:
        """Subgraph around entity (1:1 with Rust get_entity_graph)."""
        entities = []
        relationships = []
        node = await self._graph.get_node(entity_name)
        if node:
            props = node.properties or {}
            entities.append(ContextEntity(
                name=props.get("name", entity_name),
                entity_type=props.get("entity_type", "UNKNOWN"),
                description=props.get("description", ""),
                score=1.0,
            ))
            for edge in await self._graph.get_node_edges(entity_name):
                relationships.append(ContextRelationship(
                    source=edge.source,
                    target=edge.target,
                    relation_type=(edge.properties or {}).get("relation_type", "RELATED"),
                    description=(edge.properties or {}).get("description", ""),
                    score=1.0,
                ))
                target_node = await self._graph.get_node(edge.target)
                if target_node:
                    tp = target_node.properties or {}
                    entities.append(ContextEntity(
                        name=tp.get("name", edge.target),
                        entity_type=tp.get("entity_type", "UNKNOWN"),
                        description=tp.get("description", ""),
                        score=1.0,
                    ))
        return QueryContext(entities=entities, relationships=relationships)
    async def health_check(self) -> bool:
        """Health check (1:1 with Rust health_check)."""
        return self._initialized

    async def finalize(self) -> None:
        """Clean up (1:1 with Rust finalize)."""
        pass
