# edgequake.tasks.storage — Task storage abstraction (1:1 with Rust storage.rs + memory.rs)

from __future__ import annotations

import copy
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, List, Optional
from uuid import UUID

from .error import TaskError
from .types_ import Task, TaskStatus, TaskType


@dataclass
class TaskFilter:
    """Task filter (1:1 with Rust TaskFilter)."""
    tenant_id: Optional[UUID] = None
    workspace_id: Optional[UUID] = None
    status: Optional[TaskStatus] = None
    task_type: Optional[TaskType] = None


class SortField(str, Enum):
    CREATED_AT = "created_at"
    UPDATED_AT = "updated_at"


class SortOrder(str, Enum):
    ASC = "asc"
    DESC = "desc"


@dataclass
class Pagination:
    """Pagination (1:1 with Rust Pagination)."""
    page: int = 1
    page_size: int = 20
    sort_by: SortField = SortField.CREATED_AT
    order: SortOrder = SortOrder.DESC


@dataclass
class TaskList:
    """Task list response (1:1 with Rust TaskList)."""
    tasks: List[Task]
    total: int
    page: int
    page_size: int
    total_pages: int


@dataclass
class TaskStatistics:
    """Task statistics (1:1 with Rust TaskStatistics)."""
    pending: int = 0
    processing: int = 0
    indexed: int = 0
    failed: int = 0
    cancelled: int = 0
    total: int = 0


@dataclass
class QueueMetrics:
    """Queue metrics (1:1 with Rust QueueMetrics)."""
    pending_count: int = 0
    processing_count: int = 0
    active_workers: int = 0
    max_workers: int = 4
    worker_utilization: int = 0
    avg_wait_time_seconds: float = 0.0
    max_wait_time_seconds: float = 0.0
    throughput_per_minute: float = 0.0
    estimated_queue_time_seconds: float = 0.0
    rate_limited: bool = False
    timestamp: datetime = field(default_factory=lambda: datetime.now(timezone.utc))


class TaskStorage(ABC):
    """Task storage backend (1:1 with Rust TaskStorage trait)."""

    @abstractmethod
    async def create_task(self, task: Task) -> None:
        pass

    @abstractmethod
    async def get_task(self, track_id: str) -> Optional[Task]:
        pass

    @abstractmethod
    async def update_task(self, task: Task) -> None:
        pass

    @abstractmethod
    async def delete_task(self, track_id: str) -> None:
        pass

    @abstractmethod
    async def list_tasks(self, filter_: TaskFilter, pagination: Pagination) -> TaskList:
        pass

    @abstractmethod
    async def get_statistics(self, filter_: TaskFilter) -> TaskStatistics:
        pass

    @abstractmethod
    async def get_queue_metrics_filtered(
        self,
        tenant_id: Optional[UUID] = None,
        workspace_id: Optional[UUID] = None,
    ) -> QueueMetrics:
        pass


class MemoryTaskStorage(TaskStorage):
    """In-memory task storage (1:1 with Rust MemoryTaskStorage)."""

    def __init__(self) -> None:
        self._tasks: Dict[str, Task] = {}
        self._lock: Optional[Any] = None  # asyncio.Lock set on first use if needed

    async def create_task(self, task: Task) -> None:
        if task.track_id in self._tasks:
            raise TaskError.storage_error(f"Task already exists: {task.track_id}")
        self._tasks[task.track_id] = _copy_task(task)

    async def get_task(self, track_id: str) -> Optional[Task]:
        t = self._tasks.get(track_id)
        return _copy_task(t) if t else None

    async def update_task(self, task: Task) -> None:
        if task.track_id not in self._tasks:
            raise TaskError.task_not_found(task.track_id)
        self._tasks[task.track_id] = _copy_task(task)

    async def delete_task(self, track_id: str) -> None:
        if self._tasks.pop(track_id, None) is None:
            raise TaskError.task_not_found(track_id)

    def _matches_filter(self, task: Task, f: TaskFilter) -> bool:
        if f.tenant_id is not None and task.tenant_id != f.tenant_id:
            return False
        if f.workspace_id is not None and task.workspace_id != f.workspace_id:
            return False
        if f.status is not None and task.status != f.status:
            return False
        if f.task_type is not None and task.task_type != f.task_type:
            return False
        return True

    async def list_tasks(self, filter_: TaskFilter, pagination: Pagination) -> TaskList:
        filtered = [t for t in self._tasks.values() if self._matches_filter(t, filter_)]
        key = lambda t: (t.created_at if pagination.sort_by == SortField.CREATED_AT else t.updated_at)
        filtered.sort(key=key, reverse=(pagination.order == SortOrder.DESC))
        total = len(filtered)
        total_pages = max(1, (total + pagination.page_size - 1) // pagination.page_size)
        start = (pagination.page - 1) * pagination.page_size
        end = start + pagination.page_size
        page_tasks = [_copy_task(t) for t in filtered[start:end]]
        return TaskList(tasks=page_tasks, total=total, page=pagination.page, page_size=pagination.page_size, total_pages=total_pages)

    async def get_statistics(self, filter_: TaskFilter) -> TaskStatistics:
        stats = TaskStatistics()
        for task in self._tasks.values():
            if not self._matches_filter(task, filter_):
                continue
            stats.total += 1
            if task.status == TaskStatus.PENDING:
                stats.pending += 1
            elif task.status == TaskStatus.PROCESSING:
                stats.processing += 1
            elif task.status == TaskStatus.INDEXED:
                stats.indexed += 1
            elif task.status == TaskStatus.FAILED:
                stats.failed += 1
            elif task.status == TaskStatus.CANCELLED:
                stats.cancelled += 1
        return stats

    async def get_queue_metrics_filtered(
        self,
        tenant_id: Optional[UUID] = None,
        workspace_id: Optional[UUID] = None,
    ) -> QueueMetrics:
        from datetime import timedelta

        now = datetime.now(timezone.utc)
        five_minutes_ago = now - timedelta(minutes=5)
        pending_count = 0
        processing_count = 0
        wait_times: List[float] = []
        max_wait_time = 0.0
        recent_completed = 0

        for task in self._tasks.values():
            if tenant_id is not None and task.tenant_id != tenant_id:
                continue
            if workspace_id is not None and task.workspace_id != workspace_id:
                continue
            if task.status == TaskStatus.PENDING:
                pending_count += 1
                wait = (now - task.created_at).total_seconds()
                max_wait_time = max(max_wait_time, wait)
            elif task.status == TaskStatus.PROCESSING:
                processing_count += 1
                if task.started_at:
                    wait_times.append((task.started_at - task.created_at).total_seconds())
            elif task.status == TaskStatus.INDEXED and task.completed_at:
                if task.completed_at > five_minutes_ago:
                    recent_completed += 1
                if task.started_at:
                    wait_times.append((task.started_at - task.created_at).total_seconds())

        avg_wait = sum(wait_times) / len(wait_times) if wait_times else 0.0
        throughput = recent_completed / 5.0
        estimated_queue = (pending_count / throughput * 60.0) if throughput > 0 else (pending_count * avg_wait if avg_wait > 0 else 0.0)
        max_workers = 4
        active = min(processing_count, max_workers)
        utilization = int((active / max_workers) * 100)

        return QueueMetrics(
            pending_count=pending_count,
            processing_count=processing_count,
            active_workers=active,
            max_workers=max_workers,
            worker_utilization=utilization,
            avg_wait_time_seconds=avg_wait,
            max_wait_time_seconds=max_wait_time,
            throughput_per_minute=throughput,
            estimated_queue_time_seconds=estimated_queue,
            rate_limited=False,
            timestamp=now,
        )


def _copy_task(t: Task) -> Task:
    """Return a deep copy of task for storage isolation."""
    return Task(
        track_id=t.track_id,
        tenant_id=t.tenant_id,
        workspace_id=t.workspace_id,
        task_type=t.task_type,
        status=t.status,
        created_at=t.created_at,
        updated_at=t.updated_at,
        started_at=t.started_at,
        completed_at=t.completed_at,
        error_message=t.error_message,
        error=t.error,
        retry_count=t.retry_count,
        max_retries=t.max_retries,
        consecutive_timeout_failures=t.consecutive_timeout_failures,
        circuit_breaker_tripped=t.circuit_breaker_tripped,
        task_data=copy.deepcopy(t.task_data),
        metadata=copy.deepcopy(t.metadata) if t.metadata else None,
        progress=t.progress,
        result=copy.deepcopy(t.result) if t.result else None,
    )
