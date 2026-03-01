# edgequake.query.vector_filter — Filter vector results by type (1:1 with Rust vector_filter.rs)

from __future__ import annotations

from enum import Enum
from typing import List

from edgequake.storage.types import VectorSearchResult


class VectorType(str, Enum):
    """Vector type in metadata (1:1 with Rust VectorType)."""

    CHUNK = "chunk"
    ENTITY = "entity"
    RELATIONSHIP = "relationship"

    def as_str(self) -> str:
        return self.value


def filter_by_type(
    results: List[VectorSearchResult], vector_type: VectorType
) -> List[VectorSearchResult]:
    """Filter vector search results by type (1:1 with Rust filter_by_type)."""
    type_str = vector_type.as_str()
    return [
        r
        for r in results
        if (r.metadata.get("type") or "") == type_str
    ]
