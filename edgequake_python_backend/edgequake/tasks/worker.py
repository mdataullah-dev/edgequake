# edgequake.tasks.worker — Worker pool (1:1 with Rust worker.rs)

from __future__ import annotations

import asyncio
import logging
from abc import ABC, abstractmethod
from typing import Any, Dict, Optional

from .error import TaskError
from .queue import TaskQueue
from .storage import TaskStorage
from .types_ import Task, TaskFailureInfo

logger = logging.getLogger(__name__)


class TaskProcessError(Exception):
    """Raised by processor with optional structured failure info."""
    def __init__(self, message: str, failure_info: Optional[TaskFailureInfo] = None):
        super().__init__(message)
        self.message = message
        self.failure_info = failure_info


def calculate_backoff_delay(
    attempt: int,
    initial_delay_ms: int,
    max_delay_ms: int,
    multiplier: float,
) -> int:
    """Exponential backoff delay in ms (1:1 with Rust calculate_backoff_delay)."""
    delay = initial_delay_ms * (multiplier ** attempt)
    return min(int(delay), max_delay_ms)


class TaskProcessor(ABC):
    """Task processor (1:1 with Rust TaskProcessor)."""

    @abstractmethod
    async def process(self, task: Task) -> Dict[str, Any]:
        """Process task; return result dict on success. Raise TaskProcessError or TaskError on failure."""
        pass


class WorkerPoolConfig:
    """Worker pool config (1:1 with Rust WorkerPoolConfig)."""
    def __init__(
        self,
        num_workers: int = 2,
        auto_retry: bool = True,
        initial_retry_delay_ms: int = 1000,
        max_retry_delay_ms: int = 60_000,
        backoff_multiplier: float = 2.0,
    ):
        self.num_workers = num_workers
        self.auto_retry = auto_retry
        self.initial_retry_delay_ms = initial_retry_delay_ms
        self.max_retry_delay_ms = max_retry_delay_ms
        self.backoff_multiplier = backoff_multiplier


class WorkerPool:
    """Worker pool (1:1 with Rust WorkerPool): start N workers, graceful shutdown, retry with backoff."""

    def __init__(
        self,
        config: WorkerPoolConfig,
        queue: TaskQueue,
        storage: TaskStorage,
        processor: TaskProcessor,
    ) -> None:
        self._config = config
        self._queue = queue
        self._storage = storage
        self._processor = processor
        self._shutdown_event: Optional[asyncio.Event] = None
        self._handles: list[asyncio.Task[None]] = []

    def start(self) -> None:
        self._shutdown_event = asyncio.Event()
        for worker_id in range(self._config.num_workers):
            t = asyncio.create_task(self._worker_loop(worker_id))
            self._handles.append(t)
        logger.info("Worker pool started with %s workers", self._config.num_workers)

    async def shutdown(self) -> None:
        logger.info("Shutting down worker pool")
        if self._shutdown_event:
            self._shutdown_event.set()
        for t in self._handles:
            t.cancel()
            try:
                await t
            except asyncio.CancelledError:
                pass
        self._handles.clear()
        logger.info("Worker pool shut down complete")

    async def _worker_loop(self, worker_id: int) -> None:
        logger.info("Worker %s started", worker_id)
        while self._shutdown_event and not self._shutdown_event.is_set():
            try:
                # Wait for either shutdown or a task (with timeout so we can check shutdown)
                task = await asyncio.wait_for(
                    self._queue.receive(),
                    timeout=1.0,
                )
            except asyncio.TimeoutError:
                continue
            except TaskError:
                if self._queue.is_closed():
                    logger.info("Worker %s queue closed", worker_id)
                break
            except asyncio.CancelledError:
                break

            task_id = task.track_id
            logger.info("Worker %s processing task: %s", worker_id, task_id)

            task.mark_processing()
            try:
                await self._storage.update_task(task)
            except Exception as e:
                logger.error("Failed to update task status: %s", e)

            try:
                result = await self._processor.process(task)
                task.mark_success(result)
                logger.info("Worker %s completed task: %s", worker_id, task_id)
            except TaskProcessError as e:
                if e.failure_info:
                    task.mark_failed_with_details(e.failure_info)
                else:
                    task.mark_failed(e.message)
                if task.circuit_breaker_tripped:
                    logger.error(
                        "Worker %s task %s permanently failed: Circuit breaker tripped after %s consecutive timeouts",
                        worker_id, task_id, task.consecutive_timeout_failures,
                    )
                else:
                    logger.error(
                        "Worker %s failed task %s: %s (consecutive timeouts: %s)",
                        worker_id, task_id, e.message, task.consecutive_timeout_failures,
                    )
                if self._config.auto_retry and task.can_retry() and not task.circuit_breaker_tripped:
                    delay_ms = calculate_backoff_delay(
                        task.retry_count,
                        self._config.initial_retry_delay_ms,
                        self._config.max_retry_delay_ms,
                        self._config.backoff_multiplier,
                    )
                    logger.warning(
                        "Task %s will be retried (attempt %s/%s) after %s ms",
                        task_id, task.retry_count + 1, task.max_retries, delay_ms,
                    )
                    retry_task = task
                    retry_queue = self._queue
                    asyncio.create_task(self._delayed_requeue(retry_task, retry_queue, delay_ms))
            except Exception as e:
                task.mark_failed(str(e))
                logger.exception("Worker %s failed task %s: %s", worker_id, task_id, e)
                if self._config.auto_retry and task.can_retry() and not task.circuit_breaker_tripped:
                    delay_ms = calculate_backoff_delay(
                        task.retry_count,
                        self._config.initial_retry_delay_ms,
                        self._config.max_retry_delay_ms,
                        self._config.backoff_multiplier,
                    )
                    asyncio.create_task(self._delayed_requeue(task, self._queue, delay_ms))

            try:
                await self._storage.update_task(task)
            except Exception as e:
                logger.error("Failed to update task: %s", e)

        logger.info("Worker %s stopped", worker_id)

    async def _delayed_requeue(self, task: Task, queue: TaskQueue, delay_ms: int) -> None:
        await asyncio.sleep(delay_ms / 1000.0)
        try:
            await queue.send(task)
        except Exception as e:
            logger.error("Failed to requeue task for retry: %s", e)

    def num_workers(self) -> int:
        return self._config.num_workers
