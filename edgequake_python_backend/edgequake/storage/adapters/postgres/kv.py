# edgequake.storage.adapters.postgres.kv — PostgreSQL JSONB KV (1:1 with Rust PostgresKVStorage)

from __future__ import annotations

import json
from typing import Any, Dict, List, Optional, Set

import asyncpg

from edgequake.storage.error import Database, StorageError
from edgequake.storage.traits import KVStorage

from .config import PostgresConfig
from .connection import PostgresPool


class PostgresKVStorage:
    """PostgreSQL key-value storage using JSONB."""

    def __init__(self, config: PostgresConfig) -> None:
        self._pool = PostgresPool(config)
        self._prefix = config.table_prefix()
        self._table = f"public.eq_{self._prefix}_kv"
        self._namespace = config.namespace

    def namespace(self) -> str:
        return self._namespace

    async def _ensure_table(self) -> None:
        pool = await self._pool.get()
        await pool.execute(
            f"""
            CREATE TABLE IF NOT EXISTS {self._table} (
                key TEXT PRIMARY KEY,
                value JSONB NOT NULL,
                created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
            )
            """
        )
        await pool.execute(
            f"CREATE INDEX IF NOT EXISTS eq_{self._prefix}_kv_value_gin "
            f"ON {self._table} USING GIN (value)"
        )

    async def initialize(self) -> None:
        await self._pool.initialize()
        await self._ensure_table()

    async def finalize(self) -> None:
        pass

    async def get_by_id(self, id: str) -> Optional[Dict[str, Any]]:
        pool = await self._pool.get()
        row = await pool.fetchrow(
            f"SELECT value FROM {self._table} WHERE key = $1", id
        )
        if row is None:
            return None
        return row["value"] if isinstance(row["value"], dict) else json.loads(row["value"])

    async def get_by_ids(self, ids: List[str]) -> List[Dict[str, Any]]:
        if not ids:
            return []
        pool = await self._pool.get()
        rows = await pool.fetch(
            f"SELECT value FROM {self._table} WHERE key = ANY($1::text[])",
            ids,
        )
        out = []
        for row in rows:
            v = row["value"]
            out.append(v if isinstance(v, dict) else json.loads(v))
        return out

    async def filter_keys(self, keys: Set[str]) -> Set[str]:
        if not keys:
            return set()
        pool = await self._pool.get()
        rows = await pool.fetch(
            f"SELECT key FROM {self._table} WHERE key = ANY($1::text[])",
            list(keys),
        )
        found = {r["key"] for r in rows}
        return keys - found

    async def upsert(self, data: List[tuple[str, Dict[str, Any]]]) -> None:
        if not data:
            return
        pool = await self._pool.get()
        for key, value in data:
            await pool.execute(
                f"""
                INSERT INTO {self._table} (key, value, updated_at)
                VALUES ($1, $2::jsonb, NOW())
                ON CONFLICT (key) DO UPDATE SET value = $2::jsonb, updated_at = NOW()
                """,
                key,
                json.dumps(value) if not isinstance(value, str) else value,
            )

    async def delete(self, ids: List[str]) -> None:
        if not ids:
            return
        pool = await self._pool.get()
        await pool.execute(
            f"DELETE FROM {self._table} WHERE key = ANY($1::text[])",
            ids,
        )

    async def is_empty(self) -> bool:
        pool = await self._pool.get()
        row = await pool.fetchrow(f"SELECT 1 FROM {self._table} LIMIT 1")
        return row is None

    async def count(self) -> int:
        pool = await self._pool.get()
        row = await pool.fetchrow(f"SELECT COUNT(*)::int AS c FROM {self._table}")
        return row["c"] if row else 0

    async def keys(self) -> List[str]:
        pool = await self._pool.get()
        rows = await pool.fetch(f"SELECT key FROM {self._table}")
        return [r["key"] for r in rows]

    async def clear(self) -> None:
        pool = await self._pool.get()
        await pool.execute(f"TRUNCATE {self._table}")

    async def transition_if_status(
        self, key: str, expected_status: str, new_status: str
    ) -> bool:
        pool = await self._pool.get()
        row = await pool.fetchrow(
            f"SELECT value FROM {self._table} WHERE key = $1", key
        )
        if row is None:
            return False
        val = row["value"]
        obj = val if isinstance(val, dict) else json.loads(val)
        current = str(obj.get("status", ""))
        if current != str(expected_status):
            return False
        obj["status"] = new_status
        await pool.execute(
            f"UPDATE {self._table} SET value = $2::jsonb, updated_at = NOW() WHERE key = $1",
            key,
            json.dumps(obj),
        )
        return True
