# edgequake.tasks.queue — Task queue (1:1 with Rust queue.rs)

from __future__ import annotations

import asyncio
from abc import ABC, abstractmethod
from typing import Optional

from .error import TaskError
from .types_ import Task


class TaskQueue(ABC):
    """Task queue interface (1:1 with Rust TaskQueue trait)."""

    @abstractmethod
    async def send(self, task: Task) -> None:
        """Send task to queue. Raises TaskError on failure."""
        pass

    @abstractmethod
    async def receive(self) -> Task:
        """Receive next task (blocking). Raises TaskError when closed."""
        pass

    @abstractmethod
    async def try_receive(self) -> Optional[Task]:
        """Non-blocking receive. Returns None if empty. Raises TaskError when closed."""
        pass

    @abstractmethod
    async def size(self) -> int:
        """Approximate queue size (0 if not supported)."""
        pass

    @abstractmethod
    def is_closed(self) -> bool:
        pass


class ChannelTaskQueue(TaskQueue):
    """Bounded asyncio queue (1:1 with Rust ChannelTaskQueue)."""

    def __init__(self, capacity: int = 100) -> None:
        self._queue: asyncio.Queue[Task] = asyncio.Queue(maxsize=capacity)
        self._capacity = capacity
        self._closed = False

    @property
    def capacity(self) -> int:
        return self._capacity

    async def send(self, task: Task) -> None:
        if self._closed:
            raise TaskError.queue_closed()
        await self._queue.put(task)

    async def receive(self) -> Task:
        if self._closed:
            raise TaskError.queue_closed()
        try:
            return await self._queue.get()
        except asyncio.CancelledError:
            raise TaskError.queue_closed()

    async def try_receive(self) -> Optional[Task]:
        if self._closed:
            raise TaskError.queue_closed()
        try:
            return self._queue.get_nowait()
        except asyncio.QueueEmpty:
            return None

    async def size(self) -> int:
        return self._queue.qsize()

    def is_closed(self) -> bool:
        return self._closed

    def close(self) -> None:
        self._closed = True
        # Wake any waiter by putting a sentinel or cancelling; we don't have a sentinel Task.
        # Workers can check is_closed() after receive() in a loop. So we just set _closed.
        # If queue is empty and closed, receive() would block forever - so workers must use
        # select/shield: wait on either shutdown or receive(). We'll do that in WorkerPool.


class UnboundedChannelTaskQueue(TaskQueue):
    """Unbounded queue (1:1 with Rust UnboundedChannelTaskQueue)."""

    def __init__(self) -> None:
        self._queue: asyncio.Queue[Task] = asyncio.Queue()
        self._closed = False

    async def send(self, task: Task) -> None:
        if self._closed:
            raise TaskError.queue_closed()
        self._queue.put_nowait(task)

    async def receive(self) -> Task:
        if self._closed:
            raise TaskError.queue_closed()
        try:
            return await self._queue.get()
        except asyncio.CancelledError:
            raise TaskError.queue_closed()

    async def try_receive(self) -> Optional[Task]:
        if self._closed:
            raise TaskError.queue_closed()
        try:
            return self._queue.get_nowait()
        except asyncio.QueueEmpty:
            return None

    async def size(self) -> int:
        return self._queue.qsize()

    def is_closed(self) -> bool:
        return self._closed

    def close(self) -> None:
        self._closed = True
