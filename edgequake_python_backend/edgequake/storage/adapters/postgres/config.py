# edgequake.storage.adapters.postgres.config — PostgreSQL config (1:1 with Rust PostgresConfig)

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Optional


class SslMode(str, Enum):
    disable = "disable"
    allow = "allow"
    prefer = "prefer"
    require = "require"
    verify_ca = "verify-ca"
    verify_full = "verify-full"


class VectorIndexType(str, Enum):
    none = "none"
    ivfflat = "ivfflat"
    hnsw = "hnsw"


@dataclass
class PostgresConfig:
    """PostgreSQL connection and vector config."""

    host: str = "localhost"
    port: int = 5432
    database: str = "edgequake"
    user: str = "postgres"
    password: str = ""
    namespace: str = "default"
    max_connections: int = 10
    min_connections: int = 1
    connect_timeout: float = 30.0
    idle_timeout: float = 600.0
    ssl_mode: SslMode = SslMode.prefer
    vector_index_type: VectorIndexType = VectorIndexType.hnsw
    hnsw_m: int = 16
    hnsw_ef_construction: int = 64
    ivfflat_lists: int = 100

    def connection_url(self) -> str:
        return (
            f"postgresql://{self.user}:{self.password}@{self.host}:{self.port}/{self.database}"
        )

    def table_prefix(self) -> str:
        return f"eq_{self.namespace.replace('-', '_')}"

    @classmethod
    def from_url(cls, url: str, namespace: str = "default") -> "PostgresConfig":
        """Build config from DATABASE_URL-style string."""
        # Simple parse: postgresql://user:pass@host:port/db
        from urllib.parse import urlparse
        p = urlparse(url)
        return cls(
            host=p.hostname or "localhost",
            port=p.port or 5432,
            database=(p.path or "/edgequake").lstrip("/") or "edgequake",
            user=p.username or "postgres",
            password=p.password or "",
            namespace=namespace,
        )
