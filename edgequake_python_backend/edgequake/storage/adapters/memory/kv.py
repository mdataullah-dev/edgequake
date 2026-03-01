# edgequake.storage.adapters.memory.kv — In-memory KV storage (1:1 with Rust MemoryKVStorage)

from __future__ import annotations

import asyncio
from typing import Any, Dict, List, Optional, Set

from edgequake.storage.error import Database
from edgequake.storage.traits import KVStorage


class MemoryKVStorage:
    """In-memory key-value storage. Thread-safe via asyncio lock."""

    def __init__(self, namespace: str) -> None:
        self._namespace = namespace
        self._data: Dict[str, Dict[str, Any]] = {}
        self._initialized = False
        self._lock = asyncio.Lock()

    def namespace(self) -> str:
        return self._namespace

    async def initialize(self) -> None:
        async with self._lock:
            self._initialized = True

    async def finalize(self) -> None:
        pass

    async def get_by_id(self, id: str) -> Optional[Dict[str, Any]]:
        async with self._lock:
            return self._data.get(id)

    async def get_by_ids(self, ids: List[str]) -> List[Dict[str, Any]]:
        async with self._lock:
            return [self._data[id] for id in ids if id in self._data]

    async def filter_keys(self, keys: Set[str]) -> Set[str]:
        async with self._lock:
            return {k for k in keys if k not in self._data}

    async def upsert(self, data: List[tuple[str, Dict[str, Any]]]) -> None:
        async with self._lock:
            for id, value in data:
                self._data[id] = value

    async def delete(self, ids: List[str]) -> None:
        async with self._lock:
            for id in ids:
                self._data.pop(id, None)

    async def is_empty(self) -> bool:
        async with self._lock:
            return len(self._data) == 0

    async def count(self) -> int:
        async with self._lock:
            return len(self._data)

    async def keys(self) -> List[str]:
        async with self._lock:
            return list(self._data.keys())

    async def clear(self) -> None:
        async with self._lock:
            self._data.clear()

    async def transition_if_status(
        self, key: str, expected_status: str, new_status: str
    ) -> bool:
        async with self._lock:
            val = self._data.get(key)
            if val is None:
                return False
            current = (val.get("status") if isinstance(val, dict) else None) or ""
            if str(current) != str(expected_status):
                return False
            if isinstance(val, dict):
                self._data[key] = {**val, "status": new_status}
            else:
                self._data[key] = {"status": new_status}
            return True
