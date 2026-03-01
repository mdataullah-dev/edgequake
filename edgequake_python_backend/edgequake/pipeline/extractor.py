# edgequake.pipeline.extractor — Entity and relationship extraction (1:1 with Rust extractor)

from __future__ import annotations

import re
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Protocol, runtime_checkable

from .chunker import TextChunk
from .error import PipelineError

Result = type("Result", (), {})  # Result[T] = T | PipelineError in practice


@dataclass
class ExtractedEntity:
    """An extracted entity (1:1 with Rust ExtractedEntity)."""

    name: str
    entity_type: str
    description: str
    importance: float = 0.5
    source_spans: List[str] = field(default_factory=list)
    embedding: Optional[List[float]] = None
    source_chunk_ids: List[str] = field(default_factory=list)
    source_document_id: Optional[str] = None
    source_file_path: Optional[str] = None

    @classmethod
    def new(cls, name: str, entity_type: str, description: str) -> "ExtractedEntity":
        return cls(name=name, entity_type=entity_type, description=description)

    def with_importance(self, importance: float) -> "ExtractedEntity":
        self.importance = max(0.0, min(1.0, importance))
        return self

    def with_source_span(self, span: str) -> "ExtractedEntity":
        self.source_spans.append(span)
        return self

    def with_source_chunk_id(self, chunk_id: str) -> "ExtractedEntity":
        if chunk_id not in self.source_chunk_ids:
            self.source_chunk_ids.append(chunk_id)
        return self

    def with_source_document_id(self, document_id: str) -> "ExtractedEntity":
        self.source_document_id = document_id
        return self

    def with_source_file_path(self, file_path: str) -> "ExtractedEntity":
        self.source_file_path = file_path
        return self

    def add_source_chunk_id(self, chunk_id: str) -> None:
        if chunk_id not in self.source_chunk_ids:
            self.source_chunk_ids.append(chunk_id)


@dataclass
class ExtractedRelationship:
    """An extracted relationship (1:1 with Rust ExtractedRelationship)."""

    source: str
    target: str
    relation_type: str
    description: str = ""
    weight: float = 0.5
    keywords: List[str] = field(default_factory=list)
    embedding: Optional[List[float]] = None
    source_chunk_id: Optional[str] = None
    source_document_id: Optional[str] = None
    source_file_path: Optional[str] = None

    @classmethod
    def new(cls, source: str, target: str, relation_type: str) -> "ExtractedRelationship":
        return cls(source=source, target=target, relation_type=relation_type)

    def with_description(self, desc: str) -> "ExtractedRelationship":
        self.description = desc
        return self

    def with_weight(self, weight: float) -> "ExtractedRelationship":
        self.weight = max(0.0, min(1.0, weight))
        return self

    def with_keywords(self, keywords: List[str]) -> "ExtractedRelationship":
        self.keywords = keywords
        return self

    def with_source_chunk_id(self, chunk_id: str) -> "ExtractedRelationship":
        self.source_chunk_id = chunk_id
        return self

    def with_source_document_id(self, document_id: str) -> "ExtractedRelationship":
        self.source_document_id = document_id
        return self

    def with_source_file_path(self, file_path: str) -> "ExtractedRelationship":
        self.source_file_path = file_path
        return self


@dataclass
class ExtractionResult:
    """Result of entity/relationship extraction (1:1 with Rust ExtractionResult)."""

    entities: List[ExtractedEntity] = field(default_factory=list)
    relationships: List[ExtractedRelationship] = field(default_factory=list)
    source_chunk_id: str = ""
    metadata: Dict[str, Any] = field(default_factory=dict)
    input_tokens: int = 0
    output_tokens: int = 0
    extraction_time_ms: int = 0

    @classmethod
    def new(cls, source_chunk_id: str) -> "ExtractionResult":
        return cls(source_chunk_id=source_chunk_id)

    def add_entity(self, entity: ExtractedEntity) -> None:
        self.entities.append(entity)

    def add_relationship(self, rel: ExtractedRelationship) -> None:
        self.relationships.append(rel)

    def with_token_usage(self, input_tokens: int, output_tokens: int) -> "ExtractionResult":
        self.input_tokens = input_tokens
        self.output_tokens = output_tokens
        return self

    def with_timing(self, extraction_time_ms: int) -> "ExtractionResult":
        self.extraction_time_ms = extraction_time_ms
        return self


@runtime_checkable
class EntityExtractor(Protocol):
    """Protocol for entity extraction (1:1 with Rust EntityExtractor trait)."""

    async def extract(self, chunk: TextChunk) -> ExtractionResult: ...
    def name(self) -> str: ...
    def model_name(self) -> str: ...
    def provider_name(self) -> str: ...


class SimpleExtractor:
    """Simple regex-based entity extractor for testing (1:1 with Rust SimpleExtractor)."""

    def __init__(self) -> None:
        self._patterns: Dict[str, re.Pattern] = {}
        self._patterns["PERSON"] = re.compile(r"\b[A-Z][a-z]+ [A-Z][a-z]+\b")
        self._patterns["ORGANIZATION"] = re.compile(
            r"\b[A-Z][A-Za-z]+ (?:Inc|Corp|LLC|Ltd|Company)\b"
        )

    async def extract(self, chunk: TextChunk) -> ExtractionResult:
        result = ExtractionResult.new(chunk.id)
        for entity_type, pattern in self._patterns.items():
            for m in pattern.finditer(chunk.content):
                name = m.group(0)
                span = m.group(0)
                result.add_entity(
                    ExtractedEntity.new(name, entity_type, name).with_source_span(span)
                )
        return result

    def name(self) -> str:
        return "simple"

    def model_name(self) -> str:
        return "unknown"

    def provider_name(self) -> str:
        return "unknown"


class LLMExtractor:
    """LLM-based entity extractor with JSON output (1:1 with Rust LLMExtractor)."""

    def __init__(
        self,
        llm_provider: Any,
        entity_types: Optional[List[str]] = None,
    ):
        self._llm = llm_provider
        self._entity_types = entity_types or [
            "PERSON", "ORGANIZATION", "LOCATION", "EVENT",
            "CONCEPT", "TECHNOLOGY", "PRODUCT",
        ]

    def _build_prompt(self, text: str) -> str:
        et = ", ".join(self._entity_types)
        return f"""Extract entities and relationships from the following text.

## Entity Types
{et}

## Output Format
Respond with valid JSON in this exact format:
{{
  "entities": [
    {{"name": "Entity Name", "type": "ENTITY_TYPE", "description": "Brief description"}}
  ],
  "relationships": [
    {{"source": "Source Entity", "target": "Target Entity", "type": "RELATIONSHIP_TYPE", "description": "Brief description"}}
  ]
}}

## Text to Analyze
{text}

## JSON Response"""

    def _parse_response(self, response: str, chunk_id: str) -> ExtractionResult:
        import json
        from .prompts.normalizer import normalize_entity_name

        result = ExtractionResult.new(chunk_id)
        json_str = response.strip()
        if "```json" in json_str:
            start = json_str.find("```json") + 7
            end = json_str.find("```", start)
            if end != -1:
                json_str = json_str[start:end].strip()
        elif "{" in json_str and "}" in json_str:
            start, end = json_str.find("{"), json_str.rfind("}")
            if end > start:
                json_str = json_str[start : end + 1]
        # Strip control characters (1:1 with Rust: keep \n \r \t only)
        sanitized = "".join(
            c for c in json_str
            if not (ord(c) <= 31 and c not in "\n\r\t")
        )
        try:
            parsed = json.loads(sanitized)
        except json.JSONDecodeError as e:
            raise PipelineError(f"Invalid JSON: {e}") from e
        for ent in parsed.get("entities") or []:
            name = ent.get("name") or ""
            typ = ent.get("type") or "OTHER"
            desc = ent.get("description") or ""
            if name and typ:
                norm = normalize_entity_name(name)
                if norm:
                    result.add_entity(ExtractedEntity.new(norm, typ.upper(), desc))
        for rel in parsed.get("relationships") or []:
            src = rel.get("source") or ""
            tgt = rel.get("target") or ""
            rtype = rel.get("type") or "RELATED_TO"
            desc = rel.get("description") or ""
            if src and tgt:
                result.add_relationship(
                    ExtractedRelationship.new(src, tgt, rtype).with_description(desc)
                )
        return result

    async def extract(self, chunk: TextChunk) -> ExtractionResult:
        resp = await self._llm.complete(self._build_prompt(chunk.content))
        result = self._parse_response(resp.content, chunk.id)
        result.input_tokens = getattr(resp, "prompt_tokens", 0)
        result.output_tokens = getattr(resp, "completion_tokens", 0)
        return result

    def name(self) -> str:
        return "llm"

    def model_name(self) -> str:
        return getattr(self._llm, "model", lambda: "unknown")() if callable(getattr(self._llm, "model", None)) else "unknown"

    def provider_name(self) -> str:
        return getattr(self._llm, "name", lambda: "unknown")() if callable(getattr(self._llm, "name", None)) else "unknown"


class SOTAExtractor:
    """SOTA LLM extractor with tuple format and retries (1:1 with Rust SOTAExtractor)."""

    def __init__(
        self,
        llm_provider: Any,
        entity_types: Optional[List[str]] = None,
        prompts: Optional[Any] = None,
        parser: Optional[Any] = None,
        max_retries: int = 3,
        min_entities: int = 1,
        min_relationships: int = 0,
        adaptive_max_tokens: bool = True,
    ):
        from .prompts import EntityExtractionPrompts, default_entity_types
        from .prompts.parser import HybridExtractionParser

        self._llm = llm_provider
        self._entity_types = entity_types or default_entity_types
        self._prompts = prompts or EntityExtractionPrompts()
        self._parser = parser or HybridExtractionParser()
        self._max_retries = max_retries
        self._min_entities = min_entities
        self._min_relationships = min_relationships
        self._adaptive_max_tokens = adaptive_max_tokens

    def _build_messages(self, chunk: TextChunk) -> List[Any]:
        from edgequake.llm.traits import ChatMessage, ChatRole

        system = self._prompts.system_prompt(
            self._entity_types, "English"
        )
        user = self._prompts.user_prompt(
            chunk.content[:12000], self._entity_types, "English"
        )
        return [
            ChatMessage(role=ChatRole.SYSTEM, content=system),
            ChatMessage(role=ChatRole.USER, content=user),
        ]

    async def extract(self, chunk: TextChunk) -> ExtractionResult:
        import asyncio
        from edgequake.llm.traits import CompletionOptions

        start_ms = int(time.time() * 1000)
        chunk_size_bytes = len(chunk.content)
        estimated_tokens = chunk_size_bytes // 4
        MAX_CHUNK_TOKENS = 1500

        if estimated_tokens > MAX_CHUNK_TOKENS:
            rec = 600 if chunk_size_bytes > 100_000 else (800 if chunk_size_bytes > 50_000 else 1200)
            raise PipelineError(
                f"Chunk too large for LLM processing. Chunk size: {chunk_size_bytes // 1024}KB "
                f"(~{estimated_tokens} tokens, max: {MAX_CHUNK_TOKENS}). "
                f"Suggestions: Use chunk_size={rec} or split document. Chunk ID: {chunk.id}"
            )

        messages = self._build_messages(chunk)
        if chunk_size_bytes < 25_000:
            base_max_tokens = 4096
        elif chunk_size_bytes < 75_000:
            base_max_tokens = 8192
        elif chunk_size_bytes < 125_000:
            base_max_tokens = 12288
        else:
            base_max_tokens = 16384

        MAX_RETRIES = 3
        last_error: Optional[Exception] = None
        current_max_tokens = base_max_tokens

        for attempt in range(1, MAX_RETRIES + 1):
            try:
                opts = CompletionOptions(
                    max_tokens=current_max_tokens,
                    temperature=0.0,
                )
                if hasattr(self._llm, "chat"):
                    resp = await self._llm.chat(messages, opts)
                else:
                    prompt = messages[-1].content if messages else ""
                    resp = await self._llm.complete_with_options(prompt, opts)
                content = getattr(resp, "content", str(resp))
                finish_reason = getattr(resp, "finish_reason", None) or ""

                result = self._parser.parse(content, chunk.id)
                result.input_tokens = getattr(resp, "prompt_tokens", 0)
                result.output_tokens = getattr(resp, "completion_tokens", 0)
                result.extraction_time_ms = int(time.time() * 1000) - start_ms

                if len(result.entities) >= self._min_entities or len(result.relationships) >= self._min_relationships:
                    if (finish_reason or "").lower() == "length" and current_max_tokens < 32768:
                        current_max_tokens = min(32768, current_max_tokens * 2)
                        await asyncio.sleep(0.1 * (2 ** (attempt - 1)))
                        continue
                    return result

                if self._adaptive_max_tokens and current_max_tokens < 32768:
                    current_max_tokens = min(32768, current_max_tokens * 2)
            except Exception as e:
                last_error = e
                if attempt < MAX_RETRIES:
                    current_max_tokens = min(32768, current_max_tokens * 2)
                    await asyncio.sleep(0.1 * (2 ** (attempt - 1)))
        if last_error:
            raise PipelineError(f"Extraction failed after {MAX_RETRIES} retries: {last_error}") from last_error
        raise PipelineError("Extraction produced no entities/relationships after retries")

    def name(self) -> str:
        return "sota"

    def model_name(self) -> str:
        return (self._llm.model() if hasattr(self._llm, "model") and callable(self._llm.model) else "unknown")

    def provider_name(self) -> str:
        return (self._llm.name() if hasattr(self._llm, "name") and callable(self._llm.name) else "unknown")


def _extract_json_from_response(response: str) -> str:
    """Extract JSON from potentially wrapped LLM response (1:1 with Rust extract_json_from_response)."""
    response = response.strip()
    if "```json" in response:
        start = response.find("```json") + 7
        end = response.find("```", start)
        if end != -1:
            return response[start:start + end].strip()
    if "{" in response and "}" in response:
        start, end = response.find("{"), response.rfind("}")
        if end > start:
            return response[start : end + 1]
    return response


@dataclass
class GleaningConfig:
    """Configuration for gleaning (re-extraction). 1:1 with Rust GleaningConfig."""

    max_gleaning: int = 1
    always_glean: bool = False


class GleaningExtractor:
    """Wrapper extractor that performs gleaning (multi-pass re-extraction). 1:1 with Rust GleaningExtractor."""

    def __init__(
        self,
        llm_provider: Any,
        base_extractor: EntityExtractor,
        config: Optional[GleaningConfig] = None,
    ) -> None:
        self._llm = llm_provider
        self._base = base_extractor
        self._config = config or GleaningConfig()

    def with_config(self, config: GleaningConfig) -> "GleaningExtractor":
        self._config = config
        return self

    def with_max_gleaning(self, max_gleaning: int) -> "GleaningExtractor":
        self._config.max_gleaning = max_gleaning
        return self

    def _build_gleaning_prompt(self, text: str, previous_entities: List[str]) -> str:
        prev_str = ", ".join(previous_entities)
        return f"""MANY entities and relationships were missed in the last extraction.
Please identify any ADDITIONAL entities and relationships that were not already captured.

## Already Identified Entities
{prev_str}

## Instructions
Look for entities and relationships that were missed in the previous extraction.
Focus on:
- Implicit entities (mentioned indirectly)
- Additional relationships between known entities
- Contextual entities (dates, locations, concepts)

## Output Format
Respond with valid JSON in this exact format:
{{
  "entities": [
    {{"name": "Entity Name", "type": "ENTITY_TYPE", "description": "Brief description"}}
  ],
  "relationships": [
    {{"source": "Source Entity", "target": "Target Entity", "type": "RELATIONSHIP_TYPE", "description": "Brief description"}}
  ]
}}

## Text to Re-Analyze
{text}

## JSON Response"""

    def _parse_gleaning_response(
        self, response: str
    ) -> tuple[List[ExtractedEntity], List[ExtractedRelationship]]:
        from .prompts.normalizer import normalize_entity_name

        json_str = _extract_json_from_response(response)
        import json
        parsed = json.loads(
            "".join(c for c in json_str if ord(c) >= 32 or c in "\n\r\t")
        )
        entities: List[ExtractedEntity] = []
        relationships: List[ExtractedRelationship] = []
        for ent in parsed.get("entities") or []:
            name = (ent.get("name") or "").strip()
            typ = (ent.get("type") or "OTHER").strip()
            desc = (ent.get("description") or "").strip()
            if name and typ:
                norm = normalize_entity_name(name)
                if norm:
                    entities.append(ExtractedEntity.new(norm, typ.upper(), desc))
        for rel in parsed.get("relationships") or []:
            src = (rel.get("source") or "").strip()
            tgt = (rel.get("target") or "").strip()
            rtype = (rel.get("type") or "RELATED_TO").strip()
            desc = (rel.get("description") or "").strip()
            if src and tgt:
                relationships.append(
                    ExtractedRelationship.new(src, tgt, rtype).with_description(desc)
                )
        return (entities, relationships)

    def _merge_results(
        self,
        original: ExtractionResult,
        glean_entities: List[ExtractedEntity],
        glean_relationships: List[ExtractedRelationship],
    ) -> None:
        for ge in glean_entities:
            existing = next(
                (e for e in original.entities if e.name.upper() == ge.name.upper()),
                None,
            )
            if existing:
                if len(ge.description) > len(existing.description):
                    existing.description = ge.description
                    existing.entity_type = ge.entity_type
            else:
                original.entities.append(ge)
        for gr in glean_relationships:
            existing = next(
                (
                    r
                    for r in original.relationships
                    if r.source.upper() == gr.source.upper()
                    and r.target.upper() == gr.target.upper()
                ),
                None,
            )
            if existing:
                if len(gr.description) > len(existing.description):
                    existing.description = gr.description
                    existing.relation_type = gr.relation_type
            else:
                original.relationships.append(gr)

    async def extract(self, chunk: TextChunk) -> ExtractionResult:
        result = await self._base.extract(chunk)
        if self._config.max_gleaning == 0:
            return result
        for iteration in range(self._config.max_gleaning):
            entity_names = [e.name for e in result.entities]
            prompt = self._build_gleaning_prompt(chunk.content, entity_names)
            resp = await self._llm.complete(prompt)
            result.input_tokens += getattr(resp, "prompt_tokens", 0)
            result.output_tokens += getattr(resp, "completion_tokens", 0)
            try:
                glean_entities, glean_relationships = self._parse_gleaning_response(
                    resp.content
                )
                self._merge_results(result, glean_entities, glean_relationships)
            except Exception:
                pass
        result.metadata["gleaning_iterations"] = self._config.max_gleaning
        return result

    def name(self) -> str:
        return "gleaning"

    def model_name(self) -> str:
        return getattr(self._llm, "model", lambda: "unknown")() if callable(getattr(self._llm, "model", None)) else "unknown"

    def provider_name(self) -> str:
        return getattr(self._llm, "name", lambda: "unknown")() if callable(getattr(self._llm, "name", None)) else "unknown"
