# edgequake.tasks.error — Task errors (1:1 with Rust edgequake-tasks error.rs)

from __future__ import annotations


class TaskError(Exception):
    """Task processing error (1:1 with Rust TaskError)."""

    def __init__(self, message: str):
        super().__init__(message)
        self._message = message

    @classmethod
    def task_not_found(cls, track_id: str) -> "TaskError":
        return cls(f"Task not found: {track_id}")

    @classmethod
    def cannot_cancel(cls, status: str) -> "TaskError":
        return cls(f"Task cannot be cancelled in status: {status}")

    @classmethod
    def cannot_retry(cls, reason: str) -> "TaskError":
        return cls(f"Task cannot be retried: {reason}")

    @classmethod
    def queue_full(cls) -> "TaskError":
        return cls("Queue is full")

    @classmethod
    def queue_closed(cls) -> "TaskError":
        return cls("Queue is closed")

    @classmethod
    def worker_error(cls, msg: str) -> "TaskError":
        return cls(f"Worker error: {msg}")

    @classmethod
    def storage_error(cls, msg: str) -> "TaskError":
        return cls(f"Storage error: {msg}")

    @classmethod
    def execution_error(cls, msg: str) -> "TaskError":
        return cls(f"Task execution error: {msg}")

    @classmethod
    def invalid_task_data(cls, msg: str) -> "TaskError":
        return cls(f"Invalid task data: {msg}")

    @classmethod
    def invalid_payload(cls, msg: str) -> "TaskError":
        return cls(f"Invalid payload: {msg}")

    @classmethod
    def not_found(cls, msg: str) -> "TaskError":
        return cls(f"Not found: {msg}")

    @classmethod
    def processing(cls, msg: str) -> "TaskError":
        return cls(f"Processing error: {msg}")


# Result type alias
TaskResult = tuple  # Use Union[T, TaskError] or Result pattern; in practice we raise TaskError
