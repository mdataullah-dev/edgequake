# edgequake.pipeline.pipeline — Document processing pipeline (1:1 with Rust pipeline)

from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from .chunker import Chunker, ChunkerConfig, TextChunk
from .error import PipelineError
from .extractor import EntityExtractor, ExtractionResult, ExtractedEntity, ExtractedRelationship

Result = type("Result", (), {})


@dataclass
class ChunkErrorInfo:
    """Per-chunk error info (1:1 with Rust ChunkErrorInfo)."""
    chunk_id: str
    error: str


@dataclass
class ProcessingStats:
    """Processing statistics (1:1 with Rust ProcessingStats)."""

    chunk_count: int = 0
    successful_chunks: int = 0
    failed_chunks: int = 0
    chunk_errors: Optional[List[ChunkErrorInfo]] = None
    entity_count: int = 0
    relationship_count: int = 0
    processing_time_ms: int = 0
    llm_calls: int = 0
    total_tokens: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0.0
    llm_model: Optional[str] = None
    llm_provider: Optional[str] = None
    embedding_model: Optional[str] = None
    embedding_provider: Optional[str] = None
    embedding_dimensions: Optional[int] = None
    entity_types: Optional[List[str]] = None
    relationship_types: Optional[List[str]] = None
    keywords: Optional[List[str]] = None
    chunking_strategy: Optional[str] = None
    avg_chunk_size: Optional[int] = None


@dataclass
class ProcessingResult:
    """Result of pipeline processing (1:1 with Rust ProcessingResult)."""

    document_id: str
    chunks: List[TextChunk]
    extractions: List[ExtractionResult]
    stats: ProcessingStats
    lineage: Optional[Any] = None


@dataclass
class PipelineConfig:
    """Pipeline configuration (1:1 with Rust PipelineConfig)."""

    chunker: ChunkerConfig = field(default_factory=ChunkerConfig)
    extraction_batch_size: int = 10
    embedding_batch_size: int = 100
    enable_entity_extraction: bool = True
    enable_relationship_extraction: bool = True
    enable_chunk_embeddings: bool = True
    enable_entity_embeddings: bool = True
    enable_relationship_embeddings: bool = True
    enable_lineage_tracking: bool = False
    max_concurrent_extractions: int = 16
    chunk_extraction_timeout_secs: int = 180
    chunk_max_retries: int = 3
    initial_retry_delay_ms: int = 1000


class Pipeline:
    """Document processing pipeline: chunk -> extract -> embed (1:1 with Rust Pipeline)."""

    def __init__(
        self,
        config: Optional[PipelineConfig] = None,
        *,
        extractor: Optional[EntityExtractor] = None,
        embedding_provider: Optional[Any] = None,
    ):
        self.config = config or PipelineConfig()
        self.chunker = Chunker(self.config.chunker)
        self.extractor = extractor
        self.embedding_provider = embedding_provider

    def with_extractor(self, extractor: EntityExtractor) -> "Pipeline":
        self.extractor = extractor
        return self

    def with_embedding_provider(self, provider: Any) -> "Pipeline":
        self.embedding_provider = provider
        return self

    async def _extract_parallel(
        self, chunks: List[TextChunk], extractor: EntityExtractor
    ) -> tuple[List[ExtractionResult], List[ChunkErrorInfo]]:
        sem = asyncio.Semaphore(self.config.max_concurrent_extractions)
        timeout_secs = self.config.chunk_extraction_timeout_secs
        max_retries = self.config.chunk_max_retries
        delay_ms = self.config.initial_retry_delay_ms

        async def do_one(idx: int, chunk: TextChunk) -> tuple[int, ExtractionResult | None, str | None]:
            async with sem:
                last_err: Optional[str] = None
                for attempt in range(max_retries):
                    try:
                        result = await asyncio.wait_for(
                            extractor.extract(chunk),
                            timeout=timeout_secs,
                        )
                        return (idx, result, None)
                    except asyncio.TimeoutError as e:
                        last_err = f"timeout after {timeout_secs}s"
                    except Exception as e:
                        last_err = str(e)
                    if attempt < max_retries - 1:
                        await asyncio.sleep(delay_ms / 1000.0 * (2 ** attempt))
                return (idx, None, last_err or "unknown")

        tasks = [do_one(i, c) for i, c in enumerate(chunks)]
        outcomes = await asyncio.gather(*tasks, return_exceptions=False)
        extractions: List[ExtractionResult | None] = [None] * len(chunks)
        chunk_errors: List[ChunkErrorInfo] = []
        for idx, result, err in outcomes:
            if result is not None:
                extractions[idx] = result
            else:
                chunk_errors.append(ChunkErrorInfo(chunk_id=chunks[idx].id, error=err or "unknown"))
        return ([e for e in extractions if e is not None], chunk_errors)

    async def process(
        self, document_id: str, content: str
    ) -> ProcessingResult:
        start_ms = int(time.time() * 1000)
        stats = ProcessingStats()

        chunks = await self.chunker.chunk_async(content, document_id)
        stats.chunk_count = len(chunks)
        stats.chunking_strategy = f"sliding_window_{self.config.chunker.chunk_size}"
        if chunks:
            total_chars = sum(len(c.content) for c in chunks)
            stats.avg_chunk_size = total_chars // len(chunks)

        extractions: List[ExtractionResult] = []
        if (self.config.enable_entity_extraction or self.config.enable_relationship_extraction) and self.extractor:
            stats.llm_model = getattr(self.extractor, "model_name", lambda: None)()
            stats.llm_provider = getattr(self.extractor, "provider_name", lambda: None)()
            extractions, chunk_errors = await self._extract_parallel(chunks, self.extractor)
            stats.chunk_errors = chunk_errors if chunk_errors else None
            stats.failed_chunks = len(chunk_errors)
            for ext in extractions:
                chunk_id = ext.source_chunk_id
                for e in ext.entities:
                    e.add_source_chunk_id(chunk_id)
                for r in ext.relationships:
                    if not r.source_chunk_id:
                        r.source_chunk_id = chunk_id
            total_in, total_out = 0, 0
            entity_types_set: set = set()
            rel_types_set: set = set()
            keywords_set: set = set()
            for ext in extractions:
                stats.entity_count += len(ext.entities)
                stats.relationship_count += len(ext.relationships)
                stats.llm_calls += 1
                total_in += ext.input_tokens
                total_out += ext.output_tokens
                for e in ext.entities:
                    entity_types_set.add(e.entity_type)
                for r in ext.relationships:
                    rel_types_set.add(r.relation_type)
                    keywords_set.update(r.keywords[:5])
            stats.input_tokens = total_in
            stats.output_tokens = total_out
            stats.total_tokens = total_in + total_out
            stats.entity_types = list(entity_types_set) if entity_types_set else None
            stats.relationship_types = list(rel_types_set) if rel_types_set else None
            stats.keywords = sorted(keywords_set)[:50] if keywords_set else None
            stats.successful_chunks = len(extractions)

        if self.embedding_provider:
            stats.embedding_model = (
                self.embedding_provider.model()
                if hasattr(self.embedding_provider, "model") and callable(self.embedding_provider.model)
                else None
            )
            stats.embedding_provider = (
                self.embedding_provider.name()
                if hasattr(self.embedding_provider, "name") and callable(self.embedding_provider.name)
                else None
            )
            stats.embedding_dimensions = (
                self.embedding_provider.dimension()
                if hasattr(self.embedding_provider, "dimension") and callable(self.embedding_provider.dimension)
                else None
            )
            if self.config.enable_chunk_embeddings and chunks:
                texts = [c.content for c in chunks]
                embeddings = await self.embedding_provider.embed(texts)
                for c, emb in zip(chunks, embeddings):
                    c.embedding = emb
            if self.config.enable_entity_embeddings:
                all_entity_texts = []
                indices = []
                for ext_idx, ext in enumerate(extractions):
                    for ent_idx, ent in enumerate(ext.entities):
                        all_entity_texts.append(f"{ent.name}: {ent.description}")
                        indices.append((ext_idx, ent_idx))
                if all_entity_texts:
                    embs = await self.embedding_provider.embed(all_entity_texts)
                    for (ext_idx, ent_idx), emb in zip(indices, embs):
                        extractions[ext_idx].entities[ent_idx].embedding = emb
            if self.config.enable_relationship_embeddings:
                all_rel_texts = []
                indices = []
                for ext_idx, ext in enumerate(extractions):
                    for rel_idx, r in enumerate(ext.relationships):
                        all_rel_texts.append(
                            f"{', '.join(r.keywords)}\t{r.source}->{r.target}\n{r.description}"
                        )
                        indices.append((ext_idx, rel_idx))
                if all_rel_texts:
                    embs = await self.embedding_provider.embed(all_rel_texts)
                    for (ext_idx, rel_idx), emb in zip(indices, embs):
                        extractions[ext_idx].relationships[rel_idx].embedding = emb

        stats.processing_time_ms = int(time.time() * 1000) - start_ms
        return ProcessingResult(
            document_id=document_id,
            chunks=chunks,
            extractions=extractions,
            stats=stats,
            lineage=None,
        )
