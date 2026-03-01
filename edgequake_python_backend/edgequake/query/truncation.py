# edgequake.query.truncation — Token-based truncation (1:1 with Rust truncation.rs)

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import List

from .context import QueryContext, RetrievedChunk, RetrievedEntity, RetrievedRelationship
from .tokenizer import SimpleTokenizer


@dataclass
class TruncationConfig:
    """Token-based truncation config (1:1 with Rust TruncationConfig)."""

    max_entity_tokens: int = 10000
    max_relation_tokens: int = 10000
    max_total_tokens: int = 30000


def truncate_entities(
    entities: List[RetrievedEntity],
    max_tokens: int,
    tokenizer: SimpleTokenizer,
) -> List[RetrievedEntity]:
    """Truncate entities to fit token limit (1:1 with Rust truncate_entities)."""
    result: List[RetrievedEntity] = []
    total = 0
    for e in entities:
        formatted = f"Entity: {e.name} ({e.entity_type})\n{e.description}\n"
        n = tokenizer.count_tokens(formatted)
        if total + n <= max_tokens:
            result.append(e)
            total += n
        else:
            break
    return result


def truncate_relationships(
    relationships: List[RetrievedRelationship],
    max_tokens: int,
    tokenizer: SimpleTokenizer,
) -> List[RetrievedRelationship]:
    """Truncate relationships to fit token limit (1:1 with Rust truncate_relationships)."""
    result: List[RetrievedRelationship] = []
    total = 0
    for r in relationships:
        formatted = f"Relationship: {r.source} -> {r.target} ({r.relation_type})\n"
        n = tokenizer.count_tokens(formatted)
        if total + n <= max_tokens:
            result.append(r)
            total += n
        else:
            break
    return result


def truncate_chunks(
    chunks: List[RetrievedChunk],
    max_tokens: int,
    tokenizer: SimpleTokenizer,
) -> List[RetrievedChunk]:
    """Truncate chunks to fit token limit (1:1 with Rust truncate_chunks)."""
    result: List[RetrievedChunk] = []
    total = 0
    for c in chunks:
        n = c.token_count or tokenizer.count_tokens(c.content)
        if total + n <= max_tokens:
            result.append(c)
            total += n
        else:
            break
    return result


def balance_context(
    context: QueryContext,
    config: TruncationConfig,
    tokenizer: SimpleTokenizer,
) -> QueryContext:
    """Balance context to fit within total token limit (1:1 with Rust balance_context).
    First pass: apply individual limits. If total still > max_total, proportional reduction."""
    # First pass: individual limits (chunk budget = remainder)
    max_chunk_tokens = max(
        0,
        config.max_total_tokens
        - config.max_entity_tokens
        - config.max_relation_tokens,
    )
    entities = truncate_entities(
        context.entities, config.max_entity_tokens, tokenizer
    )
    relationships = truncate_relationships(
        context.relationships, config.max_relation_tokens, tokenizer
    )
    chunks = truncate_chunks(context.chunks, max_chunk_tokens, tokenizer)

    # Current total (same formula as Rust: name+description, source->target, content)
    entity_tokens = sum(
        tokenizer.count_tokens(f"{e.name} {e.description}") for e in entities
    )
    rel_tokens = sum(
        tokenizer.count_tokens(f"{r.source} -> {r.target}") for r in relationships
    )
    chunk_tokens = sum(tokenizer.count_tokens(c.content) for c in chunks)
    total = entity_tokens + rel_tokens + chunk_tokens

    if total <= config.max_total_tokens:
        out = QueryContext.new()
        for e in entities:
            out.add_entity(e)
        for r in relationships:
            out.add_relationship(r)
        for c in chunks:
            out.add_chunk(c)
        return out

    # Proportional reduction (1:1 with Rust)
    reduction_ratio = config.max_total_tokens / total
    new_entity_count = max(1, int(math.ceil(len(entities) * reduction_ratio)))
    new_rel_count = int(math.ceil(len(relationships) * reduction_ratio))
    new_chunk_count = int(math.ceil(len(chunks) * reduction_ratio))
    entities = entities[:new_entity_count]
    relationships = relationships[:new_rel_count]
    chunks = chunks[:new_chunk_count]

    out = QueryContext.new()
    out.is_truncated = True
    for e in entities:
        out.add_entity(e)
    for r in relationships:
        out.add_relationship(r)
    for c in chunks:
        out.add_chunk(c)
    return out
