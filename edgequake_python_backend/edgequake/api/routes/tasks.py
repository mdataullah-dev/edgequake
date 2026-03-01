# Task endpoints (1:1 with Rust handlers/tasks)

from __future__ import annotations

from typing import Any, Dict, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request

from edgequake.auth import AuthContext, get_optional_auth
from edgequake.tasks import (
    MemoryTaskStorage,
    Task,
    TaskStatus,
    TaskType,
)
from edgequake.tasks.storage import Pagination, SortField, SortOrder, TaskFilter

router = APIRouter(prefix="/tasks", tags=["Tasks"])


def _task_to_dict(task: Task) -> Dict[str, Any]:
    """Convert Task to API response dict (1:1 with Rust task JSON)."""
    err = None
    if task.error:
        err = {
            "message": task.error.message,
            "step": task.error.step,
            "reason": task.error.reason,
            "suggestion": task.error.suggestion,
            "retryable": task.error.retryable,
        }
    progress = None
    if task.progress:
        progress = {
            "current_step": task.progress.current_step,
            "total_steps": task.progress.total_steps,
            "percent_complete": task.progress.percent_complete,
        }
    return {
        "track_id": task.track_id,
        "tenant_id": str(task.tenant_id),
        "workspace_id": str(task.workspace_id),
        "task_type": task.task_type.value,
        "status": task.status.value,
        "created_at": task.created_at.isoformat() if task.created_at else "",
        "updated_at": task.updated_at.isoformat() if task.updated_at else "",
        "started_at": task.started_at.isoformat() if task.started_at else None,
        "completed_at": task.completed_at.isoformat() if task.completed_at else None,
        "error_message": task.error_message,
        "error": err,
        "retry_count": task.retry_count,
        "max_retries": task.max_retries,
        "consecutive_timeout_failures": task.consecutive_timeout_failures,
        "circuit_breaker_tripped": task.circuit_breaker_tripped,
        "progress": progress,
        "result": task.result,
        "metadata": task.metadata,
    }


def _get_storage(request: Request) -> MemoryTaskStorage:
    storage = getattr(request.app.state, "task_storage", None)
    if not storage:
        raise HTTPException(status_code=503, detail="Task queue not available")
    return storage


@router.get("/{track_id}")
async def get_task(
    request: Request,
    track_id: str,
    auth: AuthContext = Depends(get_optional_auth),
) -> Dict[str, Any]:
    """Get task status (1:1 with Rust get_task)."""
    storage = _get_storage(request)
    task = await storage.get_task(track_id)
    if not task:
        raise HTTPException(status_code=404, detail=f"Task not found: {track_id}")
    return _task_to_dict(task)


@router.get("")
async def list_tasks(
    request: Request,
    tenant_id: Optional[str] = None,
    workspace_id: Optional[str] = None,
    status: Optional[str] = None,
    task_type: Optional[str] = None,
    page: Optional[int] = 1,
    page_size: Optional[int] = 20,
    sort: Optional[str] = "created_at",
    order: Optional[str] = "desc",
    auth: AuthContext = Depends(get_optional_auth),
) -> Dict[str, Any]:
    """List tasks (1:1 with Rust list_tasks)."""
    storage = _get_storage(request)
    _status = None
    if status:
        try:
            _status = TaskStatus(status)
        except ValueError:
            pass
    _task_type = None
    if task_type:
        try:
            _task_type = TaskType(task_type)
        except ValueError:
            pass
    filter_ = TaskFilter(
        tenant_id=UUID(tenant_id) if tenant_id else None,
        workspace_id=UUID(workspace_id) if workspace_id else None,
        status=_status,
        task_type=_task_type,
    )
    sort_by = SortField.UPDATED_AT if sort == "updated_at" else SortField.CREATED_AT
    order_ = SortOrder.ASC if order == "asc" else SortOrder.DESC
    pagination = Pagination(page=page or 1, page_size=page_size or 20, sort_by=sort_by, order=order_)
    result = await storage.list_tasks(filter_, pagination)
    stats = await storage.get_statistics(filter_)
    return {
        "tasks": [_task_to_dict(t) for t in result.tasks],
        "pagination": {
            "total": result.total,
            "page": result.page,
            "page_size": result.page_size,
            "total_pages": result.total_pages,
        },
        "statistics": {
            "pending": stats.pending,
            "processing": stats.processing,
            "indexed": stats.indexed,
            "failed": stats.failed,
            "cancelled": stats.cancelled,
            "total": stats.total,
        },
    }


@router.post("/{track_id}/cancel")
async def cancel_task(
    request: Request,
    track_id: str,
    auth: AuthContext = Depends(get_optional_auth),
) -> Dict[str, Any]:
    """POST /tasks/{track_id}/cancel — 1:1 with Rust cancel_task."""
    storage = _get_storage(request)
    task = await storage.get_task(track_id)
    if not task:
        raise HTTPException(status_code=404, detail=f"Task not found: {track_id}")
    if task.status in (TaskStatus.INDEXED, TaskStatus.CANCELLED):
        raise HTTPException(status_code=409, detail=f"Cannot cancel task in status: {task.status.value}")
    task.mark_cancelled()
    await storage.update_task(task)
    return _task_to_dict(task)


@router.post("/{track_id}/retry")
async def retry_task(
    request: Request,
    track_id: str,
    auth: AuthContext = Depends(get_optional_auth),
) -> Dict[str, Any]:
    """POST /tasks/{track_id}/retry — 1:1 with Rust retry_task."""
    storage = _get_storage(request)
    task = await storage.get_task(track_id)
    if not task:
        raise HTTPException(status_code=404, detail=f"Task not found: {track_id}")
    if not task.can_retry():
        raise HTTPException(status_code=409, detail="Cannot retry task: not in failed status or retries exhausted")
    task.status = TaskStatus.PENDING
    task.updated_at = task.updated_at  # keep; mark_failed doesn't clear completed_at for retry - we leave as-is
    await storage.update_task(task)
    queue = getattr(request.app.state, "task_queue", None)
    if queue:
        await queue.send(task)
    return _task_to_dict(task)
