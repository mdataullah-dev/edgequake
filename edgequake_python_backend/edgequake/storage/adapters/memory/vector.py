# edgequake.storage.adapters.memory.vector — In-memory vector storage (1:1 with Rust MemoryVectorStorage)

from __future__ import annotations

import asyncio
import math
from typing import Any, Dict, List, Optional

from edgequake.storage.error import InvalidQuery, StorageError
from edgequake.storage.types import VectorSearchResult
from edgequake.storage.traits import VectorStorage


def _cosine_similarity(a: List[float], b: List[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(x * x for x in b))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    return dot / (norm_a * norm_b)


class MemoryVectorStorage:
    """In-memory vector storage with brute-force cosine similarity."""

    def __init__(self, namespace: str, dimension: int) -> None:
        self._namespace = namespace
        self._dimension = dimension
        self._vectors: Dict[str, List[float]] = {}
        self._metadata: Dict[str, Dict[str, Any]] = {}
        self._lock = asyncio.Lock()

    def namespace(self) -> str:
        return self._namespace

    def dimension(self) -> int:
        return self._dimension

    async def initialize(self) -> None:
        pass

    async def finalize(self) -> None:
        pass

    async def query(
        self,
        query_embedding: List[float],
        top_k: int,
        filter_ids: Optional[List[str]] = None,
    ) -> List[VectorSearchResult]:
        if len(query_embedding) != self._dimension:
            raise InvalidQuery(
                f"Query dimension {len(query_embedding)} doesn't match expected {self._dimension}"
            )
        async with self._lock:
            filter_set = set(filter_ids) if filter_ids else None
            scores: List[tuple[str, float]] = []
            for id, vec in self._vectors.items():
                if filter_set is not None and id not in filter_set:
                    continue
                score = _cosine_similarity(query_embedding, vec)
                scores.append((id, score))
            scores.sort(key=lambda x: -x[1])
            return [
                VectorSearchResult(
                    id=id,
                    score=score,
                    metadata=self._metadata.get(id, {}),
                )
                for id, score in scores[:top_k]
            ]

    async def upsert(
        self, data: List[tuple[str, List[float], Dict[str, Any]]]
    ) -> None:
        async with self._lock:
            for id, vec, meta in data:
                if len(vec) != self._dimension:
                    raise InvalidQuery(
                        f"Vector dimension {len(vec)} doesn't match {self._dimension}"
                    )
                self._vectors[id] = vec
                self._metadata[id] = meta

    async def delete(self, ids: List[str]) -> None:
        async with self._lock:
            for id in ids:
                self._vectors.pop(id, None)
                self._metadata.pop(id, None)

    async def delete_entity(self, entity_name: str) -> None:
        async with self._lock:
            to_del = [id for id in self._vectors if entity_name in id]
            for id in to_del:
                self._vectors.pop(id, None)
                self._metadata.pop(id, None)

    async def delete_entity_relations(self, entity_name: str) -> None:
        async with self._lock:
            to_del = [id for id in self._vectors if entity_name in id]
            for id in to_del:
                self._vectors.pop(id, None)
                self._metadata.pop(id, None)

    async def get_by_id(self, id: str) -> Optional[List[float]]:
        async with self._lock:
            return self._vectors.get(id)

    async def get_by_ids(self, ids: List[str]) -> List[tuple[str, List[float]]]:
        async with self._lock:
            return [(id, self._vectors[id]) for id in ids if id in self._vectors]

    async def is_empty(self) -> bool:
        async with self._lock:
            return len(self._vectors) == 0

    async def count(self) -> int:
        async with self._lock:
            return len(self._vectors)

    async def clear(self) -> None:
        async with self._lock:
            self._vectors.clear()
            self._metadata.clear()

    async def clear_workspace(self, workspace_id: Any) -> int:
        """Clear vectors whose metadata.workspace_id matches. Returns count deleted (1:1 with Rust)."""
        ws_str = str(workspace_id)
        async with self._lock:
            to_del = [
                kid
                for kid, meta in self._metadata.items()
                if meta.get("workspace_id") == ws_str
            ]
            for kid in to_del:
                self._vectors.pop(kid, None)
                self._metadata.pop(kid, None)
            return len(to_del)
