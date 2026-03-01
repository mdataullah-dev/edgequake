# edgequake.storage.adapters.postgres.vector — pgvector storage (1:1 with Rust PgVectorStorage)

from __future__ import annotations

import json
from typing import Any, Dict, List, Optional
from uuid import UUID

from edgequake.storage.error import Database, InvalidQuery, StorageError
from edgequake.storage.types import VectorSearchResult
from edgequake.storage.traits import VectorStorage

from .config import PostgresConfig, VectorIndexType
from .connection import PostgresPool


def _format_embedding(embedding: List[float]) -> str:
    return "[" + ",".join(str(x) for x in embedding) + "]"


class PgVectorStorage:
    """PostgreSQL vector storage using pgvector extension."""

    def __init__(self, config: PostgresConfig, dimension: Optional[int] = None) -> None:
        self._pool = PostgresPool(config)
        self._prefix = config.table_prefix()
        self._table = f"public.eq_{self._prefix}_vectors"
        self._namespace = config.namespace
        self._dimension = dimension or 1536
        self._index_type = config.vector_index_type
        self._hnsw_m = config.hnsw_m
        self._hnsw_ef = config.hnsw_ef_construction
        self._ivfflat_lists = config.ivfflat_lists

    def namespace(self) -> str:
        return self._namespace

    def dimension(self) -> int:
        return self._dimension

    async def _create_table(self) -> None:
        pool = await self._pool.get()
        await pool.execute("CREATE EXTENSION IF NOT EXISTS vector")
        await pool.execute(
            f"""
            CREATE TABLE IF NOT EXISTS {self._table} (
                id TEXT PRIMARY KEY,
                embedding vector({self._dimension}) NOT NULL,
                metadata JSONB DEFAULT '{{}}',
                created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
            )
            """
        )
        if self._index_type == VectorIndexType.ivfflat:
            await pool.execute(
                f"CREATE INDEX IF NOT EXISTS eq_{self._prefix}_vectors_embedding_idx "
                f"ON {self._table} USING ivfflat (embedding vector_cosine_ops) WITH (lists = {self._ivfflat_lists})"
            )
        elif self._index_type == VectorIndexType.hnsw:
            await pool.execute(
                f"CREATE INDEX IF NOT EXISTS eq_{self._prefix}_vectors_embedding_idx "
                f"ON {self._table} USING hnsw (embedding vector_cosine_ops) WITH (m = {self._hnsw_m}, ef_construction = {self._hnsw_ef})"
            )

    async def initialize(self) -> None:
        await self._pool.initialize()
        await self._create_table()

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
        pool = await self._pool.get()
        vec_str = _format_embedding(query_embedding)
        if filter_ids is not None and len(filter_ids) == 0:
            return []
        if filter_ids:
            rows = await pool.fetch(
                f"""
                SELECT id, metadata, 1 - (embedding <=> $1::vector) AS score
                FROM {self._table}
                WHERE id = ANY($2::text[])
                ORDER BY embedding <=> $1::vector
                LIMIT $3
                """,
                vec_str,
                filter_ids,
                top_k,
            )
        else:
            rows = await pool.fetch(
                f"""
                SELECT id, metadata, 1 - (embedding <=> $1::vector) AS score
                FROM {self._table}
                ORDER BY embedding <=> $1::vector
                LIMIT $2
                """,
                vec_str,
                top_k,
            )
        return [
            VectorSearchResult(
                id=r["id"],
                score=float(r["score"]),
                metadata=r["metadata"] if isinstance(r["metadata"], dict) else json.loads(r["metadata"] or "{}"),
            )
            for r in rows
        ]

    async def upsert(
        self, data: List[tuple[str, List[float], Dict[str, Any]]]
    ) -> None:
        if not data:
            return
        pool = await self._pool.get()
        for id, embedding, metadata in data:
            if len(embedding) != self._dimension:
                raise InvalidQuery(
                    f"Embedding dimension mismatch: expected {self._dimension}, got {len(embedding)}"
                )
            meta_json = json.dumps(metadata) if not isinstance(metadata, str) else metadata
            await pool.execute(
                f"""
                INSERT INTO {self._table} (id, embedding, metadata)
                VALUES ($1, $2::vector, $3::jsonb)
                ON CONFLICT (id) DO UPDATE SET
                    embedding = EXCLUDED.embedding,
                    metadata = EXCLUDED.metadata
                """,
                id,
                _format_embedding(embedding),
                meta_json,
            )

    async def delete(self, ids: List[str]) -> None:
        if not ids:
            return
        pool = await self._pool.get()
        await pool.execute(
            f"DELETE FROM {self._table} WHERE id = ANY($1::text[])",
            ids,
        )

    async def delete_entity(self, entity_name: str) -> None:
        pool = await self._pool.get()
        await pool.execute(
            f"DELETE FROM {self._table} WHERE metadata->>'entity_name' = $1",
            entity_name,
        )

    async def delete_entity_relations(self, entity_name: str) -> None:
        pool = await self._pool.get()
        await pool.execute(
            f"""
            DELETE FROM {self._table}
            WHERE metadata->>'source' = $1 OR metadata->>'target' = $1
            """,
            entity_name,
            entity_name,
        )

    async def get_by_id(self, id: str) -> Optional[List[float]]:
        pool = await self._pool.get()
        row = await pool.fetchrow(
            f"SELECT embedding::text FROM {self._table} WHERE id = $1",
            id,
        )
        if row is None:
            return None
        raw = row["embedding"]
        if isinstance(raw, str):
            raw = raw.strip("[]")
            return [float(x) for x in raw.split(",")]
        return list(raw)

    async def get_by_ids(self, ids: List[str]) -> List[tuple[str, List[float]]]:
        if not ids:
            return []
        pool = await self._pool.get()
        rows = await pool.fetch(
            f"SELECT id, embedding::text FROM {self._table} WHERE id = ANY($1::text[])",
            ids,
        )
        out = []
        for r in rows:
            raw = r["embedding"]
            if isinstance(raw, str):
                raw = raw.strip("[]")
                vec = [float(x) for x in raw.split(",")]
            else:
                vec = list(raw)
            out.append((r["id"], vec))
        return out

    async def is_empty(self) -> bool:
        pool = await self._pool.get()
        row = await pool.fetchrow(f"SELECT 1 FROM {self._table} LIMIT 1")
        return row is None

    async def count(self) -> int:
        pool = await self._pool.get()
        row = await pool.fetchrow(f"SELECT COUNT(*)::int AS c FROM {self._table}")
        return row["c"] if row else 0

    async def clear(self) -> None:
        pool = await self._pool.get()
        await pool.execute(f"TRUNCATE {self._table}")

    async def clear_workspace(self, workspace_id: UUID) -> int:
        pool = await self._pool.get()
        result = await pool.execute(
            f"DELETE FROM {self._table} WHERE metadata->>'workspace_id' = $1",
            str(workspace_id),
        )
        return int(result.split()[-1]) if result else 0
