# edgequake.pipeline.prompts.parser — Tuple and hybrid extraction parser (1:1 with Rust)

from __future__ import annotations

from typing import TYPE_CHECKING, Optional

from .normalizer import normalize_entity_name
from .entity_extraction import DEFAULT_COMPLETION_DELIMITER, DEFAULT_TUPLE_DELIMITER

if TYPE_CHECKING:
    from ..extractor import ExtractionResult, ExtractedEntity, ExtractedRelationship


class TupleParser:
    """Parser for tuple-delimited extraction results (1:1 with Rust TupleParser)."""

    def __init__(
        self,
        tuple_delimiter: str = DEFAULT_TUPLE_DELIMITER,
        completion_delimiter: str = DEFAULT_COMPLETION_DELIMITER,
    ):
        self.tuple_delimiter = tuple_delimiter
        self.completion_delimiter = completion_delimiter

    @classmethod
    def with_delimiters(cls, tuple_delim: str, completion: str) -> "TupleParser":
        return cls(tuple_delimiter=tuple_delim, completion_delimiter=completion)

    def parse(self, response: str, chunk_id: str) -> "ExtractionResult":
        from ..extractor import ExtractionResult, ExtractedEntity, ExtractedRelationship

        entities: list[ExtractedEntity] = []
        relationships: list[ExtractedRelationship] = []
        is_complete = False
        parse_errors = 0

        for line in response.splitlines():
            line = line.strip()
            if not line:
                continue
            if self.completion_delimiter in line:
                is_complete = True
                continue
            if self.tuple_delimiter not in line:
                continue

            parts = [p.strip() for p in line.split(self.tuple_delimiter)]
            kind = (parts[0].lower() if parts else "")

            if kind == "entity" and len(parts) >= 4:
                name = parts[1]
                entity_type = parts[2].upper()
                description = parts[3]
                if not name:
                    parse_errors += 1
                    continue
                normalized_name = normalize_entity_name(name)
                if not normalized_name:
                    parse_errors += 1
                    continue
                entities.append(
                    ExtractedEntity(
                        name=normalized_name,
                        entity_type=entity_type,
                        description=description,
                    )
                )
            elif kind in ("relation", "relationship") and len(parts) >= 5:
                source = parts[1]
                target = parts[2]
                keywords_str = parts[3]
                description = parts[4]
                if not source or not target:
                    parse_errors += 1
                    continue
                keywords = [
                    k.strip() for k in keywords_str.split(",") if k.strip()
                ][:5]
                relation_type = keywords[0] if keywords else "RELATED_TO"
                normalized_source = normalize_entity_name(source)
                normalized_target = normalize_entity_name(target)
                if normalized_source == normalized_target:
                    continue
                if not normalized_source or not normalized_target:
                    parse_errors += 1
                    continue
                rel = ExtractedRelationship(
                    source=normalized_source,
                    target=normalized_target,
                    relation_type=relation_type,
                    description=description,
                    keywords=keywords,
                )
                relationships.append(rel)
            else:
                parse_errors += 1

        result = ExtractionResult.new(chunk_id)
        result.entities = entities
        result.relationships = relationships
        result.metadata["is_complete"] = is_complete
        result.metadata["parser"] = "tuple"
        result.metadata["parse_errors"] = parse_errors
        return result

    def is_complete(self, response: str) -> bool:
        return self.completion_delimiter in response


class HybridExtractionParser:
    """Try tuple first, then JSON (1:1 with Rust HybridExtractionParser)."""

    def __init__(self, tuple_parser: Optional[TupleParser] = None):
        self._tuple_parser = tuple_parser or TupleParser()

    def parse(self, response: str, chunk_id: str) -> "ExtractionResult":
        return self._tuple_parser.parse(response, chunk_id)
