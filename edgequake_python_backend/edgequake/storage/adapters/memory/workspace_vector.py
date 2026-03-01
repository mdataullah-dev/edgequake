# edgequake.storage.adapters.memory.workspace_vector — In-memory WorkspaceVectorRegistry (1:1 with Rust)

from __future__ import annotations

import asyncio
from typing import Any, Dict, List, Optional
from uuid import UUID

from edgequake.storage.traits import VectorStorage, WorkspaceVectorConfig, WorkspaceVectorRegistry

from .vector import MemoryVectorStorage


class MemoryWorkspaceVectorRegistry:
    """In-memory workspace vector registry (1:1 with Rust MemoryWorkspaceVectorRegistry)."""

    def __init__(self, default_storage: Any) -> None:
        self._default_storage = default_storage
        self._instances: Dict[UUID, Any] = {}
        self._lock = asyncio.Lock()

    @classmethod
    def with_default_dimension(cls, dimension: int) -> "MemoryWorkspaceVectorRegistry":
        """Create registry with a default-dimension vector storage (1:1 with Rust)."""
        default = MemoryVectorStorage("default", dimension)
        return cls(default)

    async def get_or_create(self, config: WorkspaceVectorConfig) -> Any:
        async with self._lock:
            if config.workspace_id in self._instances:
                return self._instances[config.workspace_id]
            namespace = f"ws_{str(config.workspace_id)[:8]}"
            storage = MemoryVectorStorage(namespace, config.dimension)
            self._instances[config.workspace_id] = storage
            return storage

    async def get(self, workspace_id: UUID) -> Optional[Any]:
        async with self._lock:
            return self._instances.get(workspace_id)

    async def has_storage(self, workspace_id: UUID) -> bool:
        async with self._lock:
            return workspace_id in self._instances

    async def get_dimension(self, workspace_id: UUID) -> Optional[int]:
        async with self._lock:
            s = self._instances.get(workspace_id)
            return s.dimension() if s is not None else None

    async def list_workspaces(self) -> List[UUID]:
        async with self._lock:
            return list(self._instances.keys())

    async def evict(self, workspace_id: UUID) -> None:
        async with self._lock:
            self._instances.pop(workspace_id, None)

    async def clear_cache(self) -> None:
        async with self._lock:
            self._instances.clear()

    def default_storage(self) -> Any:
        return self._default_storage
