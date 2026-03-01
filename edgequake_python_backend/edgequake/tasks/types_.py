# edgequake.tasks.types_ — Task types (1:1 with Rust edgequake-tasks types.rs)

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, List, Optional
from uuid import UUID, uuid4


class TaskStatus(str, Enum):
    """Task status (1:1 with Rust TaskStatus)."""
    PENDING = "pending"
    PROCESSING = "processing"
    INDEXED = "indexed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class TaskType(str, Enum):
    """Task type (1:1 with Rust TaskType)."""
    UPLOAD = "upload"
    INSERT = "insert"
    SCAN = "scan"
    REINDEX = "reindex"
    PDF_PROCESSING = "pdf_processing"


def _truncate_preview(s: str, max_len: int) -> str:
    if len(s) <= max_len:
        return s
    end = max(0, max_len - 3)
    return s[:end] + "..."


@dataclass
class TaskFailureInfo:
    """Detailed error for failed tasks (1:1 with Rust TaskFailureInfo)."""
    message: str
    step: str
    reason: str
    suggestion: str
    retryable: bool

    @classmethod
    def new(
        cls,
        message: str,
        step: str,
        reason: str,
        suggestion: str,
        retryable: bool,
    ) -> "TaskFailureInfo":
        return cls(message=message, step=step, reason=reason, suggestion=suggestion, retryable=retryable)

    @classmethod
    def chunking(cls, reason: str) -> "TaskFailureInfo":
        return cls.new("Document chunking failed", "chunking", reason, "Check document format and encoding", True)

    @classmethod
    def timeout(cls, step: str, reason: str) -> "TaskFailureInfo":
        return cls.new(
            "Operation timed out",
            step,
            reason,
            "Document may be too large. Try: 1) Use smaller chunk size, 2) Split document, 3) Use provider with longer timeout",
            False,
        )

    def is_timeout(self) -> bool:
        return "timeout" in self.message.lower() or "timeout" in self.reason.lower() or "timed out" in self.reason.lower()

    @classmethod
    def embedding(cls, reason: str) -> "TaskFailureInfo":
        return cls.new("Embedding generation failed", "embedding", reason, "Check LLM provider connectivity and API limits", True)

    @classmethod
    def extraction(cls, reason: str) -> "TaskFailureInfo":
        return cls.new("Entity extraction failed", "extraction", reason, "Check LLM provider connectivity and API limits", True)

    @classmethod
    def indexing(cls, reason: str) -> "TaskFailureInfo":
        return cls.new("Graph indexing failed", "indexing", reason, "Check storage backend connectivity", True)

    @classmethod
    def rate_limit(cls, step: str) -> "TaskFailureInfo":
        return cls.new("Rate limit exceeded", step, "API rate limit exceeded", "Wait 30 seconds and retry, or reduce batch size", True)


@dataclass
class ChunkProgress:
    """Chunk-level progress (1:1 with Rust ChunkProgress)."""
    total_chunks: int
    processed_chunks: int = 0
    current_chunk_index: int = 0
    current_chunk_preview: str = ""
    avg_chunk_time_ms: float = 0.0
    eta_seconds: int = 0
    tokens_in: int = 0
    tokens_out: int = 0
    cost_usd: float = 0.0

    @classmethod
    def new(cls, total_chunks: int) -> "ChunkProgress":
        return cls(total_chunks=total_chunks)

    def update(
        self,
        chunk_index: int,
        chunk_preview: str,
        elapsed_ms: int,
        input_tokens: int,
        output_tokens: int,
        chunk_cost: float,
    ) -> None:
        self.processed_chunks = chunk_index + 1
        self.current_chunk_index = chunk_index
        self.current_chunk_preview = _truncate_preview(chunk_preview, 80)
        self.tokens_in += input_tokens
        self.tokens_out += output_tokens
        self.cost_usd += chunk_cost
        alpha = 0.3
        if self.processed_chunks > 0:
            if self.avg_chunk_time_ms == 0.0:
                self.avg_chunk_time_ms = float(elapsed_ms)
            else:
                self.avg_chunk_time_ms = alpha * elapsed_ms + (1.0 - alpha) * self.avg_chunk_time_ms
            remaining = max(0, self.total_chunks - self.processed_chunks)
            self.eta_seconds = int(remaining * self.avg_chunk_time_ms / 1000.0)

    def percent_complete(self) -> int:
        if self.total_chunks == 0:
            return 0
        return min(100, int((self.processed_chunks / self.total_chunks) * 100))


@dataclass
class TaskProgress:
    """Task progress (1:1 with Rust TaskProgress)."""
    current_step: str
    total_steps: int
    percent_complete: int
    chunk_progress: Optional[ChunkProgress] = None


@dataclass
class Task:
    """Task model (1:1 with Rust Task)."""
    track_id: str
    tenant_id: UUID
    workspace_id: UUID
    task_type: TaskType
    status: TaskStatus
    created_at: datetime
    updated_at: datetime
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    error_message: Optional[str] = None
    error: Optional[TaskFailureInfo] = None
    retry_count: int = 0
    max_retries: int = 3
    consecutive_timeout_failures: int = 0
    circuit_breaker_tripped: bool = False
    task_data: Dict[str, Any] = field(default_factory=dict)
    metadata: Optional[Dict[str, Any]] = None
    progress: Optional[TaskProgress] = None
    result: Optional[Dict[str, Any]] = None

    CIRCUIT_BREAKER_THRESHOLD = 3

    @classmethod
    def new(
        cls,
        tenant_id: UUID,
        workspace_id: UUID,
        task_type: TaskType,
        task_data: Dict[str, Any],
    ) -> "Task":
        now = datetime.now(timezone.utc)
        return cls(
            track_id=generate_track_id(task_type),
            tenant_id=tenant_id,
            workspace_id=workspace_id,
            task_type=task_type,
            status=TaskStatus.PENDING,
            created_at=now,
            updated_at=now,
            max_retries=3,
            task_data=task_data,
        )

    def mark_processing(self) -> None:
        self.status = TaskStatus.PROCESSING
        self.started_at = datetime.now(timezone.utc)
        self.updated_at = datetime.now(timezone.utc)

    def mark_success(self, result: Dict[str, Any]) -> None:
        self.status = TaskStatus.INDEXED
        self.completed_at = datetime.now(timezone.utc)
        self.updated_at = datetime.now(timezone.utc)
        self.result = result
        self.error = None
        self.error_message = None
        self.consecutive_timeout_failures = 0

    def mark_failed(self, error: str) -> None:
        self.status = TaskStatus.FAILED
        self.completed_at = datetime.now(timezone.utc)
        self.updated_at = datetime.now(timezone.utc)
        self.error_message = error
        self.retry_count += 1
        err_lower = error.lower()
        if "timeout" in err_lower or "timed out" in err_lower:
            self.consecutive_timeout_failures += 1
            self._check_circuit_breaker()
        else:
            self.consecutive_timeout_failures = 0

    def mark_failed_with_details(self, error: TaskFailureInfo) -> None:
        self.status = TaskStatus.FAILED
        self.completed_at = datetime.now(timezone.utc)
        self.updated_at = datetime.now(timezone.utc)
        self.error_message = error.message
        self.error = error
        if error.is_timeout():
            self.consecutive_timeout_failures += 1
            self._check_circuit_breaker()
        else:
            self.consecutive_timeout_failures = 0
        self.retry_count += 1

    def _check_circuit_breaker(self) -> None:
        if self.consecutive_timeout_failures >= self.CIRCUIT_BREAKER_THRESHOLD:
            self.circuit_breaker_tripped = True
            if self.error:
                self.error.message = (
                    f"Circuit breaker tripped: {self.consecutive_timeout_failures} consecutive timeouts. Task permanently failed."
                )
                self.error.retryable = False
            else:
                self.error_message = (
                    f"Circuit breaker tripped after {self.consecutive_timeout_failures} consecutive timeouts. "
                    "Document is too large for current LLM timeout settings. "
                    "Suggestions: 1) Use smaller chunk size (adaptive chunking), "
                    "2) Split document into smaller files, "
                    "3) Switch to provider with longer timeout (Ollama: 300s vs OpenAI: 120s)"
                )

    def mark_cancelled(self) -> None:
        self.status = TaskStatus.CANCELLED
        self.completed_at = datetime.now(timezone.utc)
        self.updated_at = datetime.now(timezone.utc)

    def update_progress(self, current_step: str, total_steps: int, percent: int) -> None:
        self.progress = TaskProgress(current_step=current_step, total_steps=total_steps, percent_complete=min(100, percent))
        self.updated_at = datetime.now(timezone.utc)

    def update_progress_with_chunks(
        self,
        current_step: str,
        total_steps: int,
        percent: int,
        chunk_progress: ChunkProgress,
    ) -> None:
        self.progress = TaskProgress(
            current_step=current_step,
            total_steps=total_steps,
            percent_complete=min(100, percent),
            chunk_progress=chunk_progress,
        )
        self.updated_at = datetime.now(timezone.utc)

    def can_retry(self) -> bool:
        if self.circuit_breaker_tripped:
            return False
        is_retryable = self.error.retryable if self.error else True
        return (
            self.status == TaskStatus.FAILED
            and self.retry_count < self.max_retries
            and is_retryable
        )

    def is_terminal(self) -> bool:
        return (
            self.status == TaskStatus.INDEXED
            or self.status == TaskStatus.CANCELLED
            or (self.status == TaskStatus.FAILED and not self.can_retry())
        )


def generate_track_id(task_type: TaskType) -> str:
    return f"{task_type.value}-{uuid4()}"


# Payload types (1:1 with Rust)
@dataclass
class DocumentUploadData:
    file_path: str
    content_type: str
    workspace_id: str
    metadata: Optional[Dict[str, Any]] = None


@dataclass
class PdfProcessingData:
    pdf_id: UUID
    tenant_id: UUID
    workspace_id: UUID
    enable_vision: bool = False
    vision_provider: str = "openai"
    vision_model: Optional[str] = None


@dataclass
class TextInsertData:
    text: str
    file_source: str
    workspace_id: str
    metadata: Optional[Dict[str, Any]] = None


@dataclass
class DirectoryScanData:
    directory_path: str
    recursive: bool = True
    file_pattern: Optional[str] = None
    workspace_id: str = ""


@dataclass
class ReindexData:
    document_ids: List[str]
    workspace_id: str
    reason: str
