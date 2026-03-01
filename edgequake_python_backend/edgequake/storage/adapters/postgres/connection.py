# edgequake.storage.adapters.postgres.connection — asyncpg pool (1:1 with Rust PostgresPool)

from __future__ import annotations

from typing import Optional

import asyncpg

from edgequake.storage.error import Connection, StorageError

from .config import PostgresConfig


class PostgresPool:
    """Asyncpg connection pool with lazy init and extension setup."""

    def __init__(self, config: PostgresConfig) -> None:
        self._config = config
        self._pool: Optional[asyncpg.Pool] = None

    def config(self) -> PostgresConfig:
        return self._config

    async def initialize(self) -> None:
        if self._pool is not None:
            return
        try:
            self._pool = await asyncpg.create_pool(
                self._config.connection_url(),
                min_size=self._config.min_connections,
                max_size=self._config.max_connections,
                command_timeout=self._config.connect_timeout,
                init=self._init_connection,
            )
        except Exception as e:
            raise Connection(f"Failed to connect: {e}") from e
        async with self._pool.acquire() as conn:
            await conn.execute("CREATE EXTENSION IF NOT EXISTS vector")

    @staticmethod
    async def _init_connection(conn: asyncpg.Connection) -> None:
        """Run per-connection: load AGE and set search_path."""
        try:
            await conn.execute("LOAD 'age'")
        except Exception:
            pass  # AGE may not be installed
        try:
            await conn.execute("SET search_path = ag_catalog, '$user', public")
        except Exception:
            pass

    async def get(self) -> asyncpg.Pool:
        if self._pool is None:
            raise Connection("Pool not initialized")
        return self._pool

    async def close(self) -> None:
        if self._pool is not None:
            await self._pool.close()
            self._pool = None
