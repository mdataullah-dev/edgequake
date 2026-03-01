# edgequake.tasks.processor — Task processor implementation (1:1 with Rust pipeline task processor)

from __future__ import annotations

from typing import Any, Dict

from .types_ import Task, TaskFailureInfo, TaskType
from .worker import TaskProcessError, TaskProcessor


class OrchestratorTaskProcessor(TaskProcessor):
    """Processes Insert and PDF/document tasks via EdgeQuake orchestrator (1:1 with Rust processor)."""

    def __init__(self, orchestrator: Any) -> None:
        self._orchestrator = orchestrator

    async def process(self, task: Task) -> Dict[str, Any]:
        if task.task_type == TaskType.INSERT:
            return await self._process_insert(task)
        if task.task_type == TaskType.PDF_PROCESSING:
            return await self._process_pdf(task)
        if task.task_type == TaskType.UPLOAD:
            return await self._process_upload(task)
        raise TaskProcessError(f"Unsupported task type: {task.task_type}", None)

    async def _process_insert(self, task: Task) -> Dict[str, Any]:
        content = task.task_data.get("content") or task.task_data.get("text") or ""
        document_id = task.task_data.get("document_id")
        if not content:
            raise TaskProcessError("Missing content/text in task_data", TaskFailureInfo.chunking("Missing content"))
        try:
            result = await self._orchestrator.insert(content, document_id)
        except Exception as e:
            msg = str(e)
            if "timeout" in msg.lower() or "timed out" in msg.lower():
                raise TaskProcessError(msg, TaskFailureInfo.timeout("extraction", msg))
            raise TaskProcessError(msg, TaskFailureInfo.extraction(msg))
        if not result.success:
            raise TaskProcessError(
                result.error or "Insert failed",
                TaskFailureInfo.extraction(result.error or "Insert failed"),
            )
        return {
            "document_id": result.document_id or "",
            "success": result.success,
            "chunks_created": getattr(result, "chunks_created", 0),
            "entities_extracted": getattr(result, "entities_extracted", 0),
            "relationships_extracted": getattr(result, "relationships_extracted", 0),
            "processing_time_ms": getattr(result, "processing_time_ms", 0),
        }

    async def _process_upload(self, task: Task) -> Dict[str, Any]:
        # Upload often carries content after upload; treat like insert
        content = task.task_data.get("content") or task.task_data.get("text") or ""
        document_id = task.task_data.get("document_id")
        if not content:
            raise TaskProcessError("Missing content in upload task_data", TaskFailureInfo.chunking("Missing content"))
        try:
            result = await self._orchestrator.insert(content, document_id)
        except Exception as e:
            msg = str(e)
            if "timeout" in msg.lower():
                raise TaskProcessError(msg, TaskFailureInfo.timeout("embedding", msg))
            raise TaskProcessError(msg, TaskFailureInfo.extraction(msg))
        if not result.success:
            raise TaskProcessError(result.error or "Upload processing failed", TaskFailureInfo.extraction(result.error or "Failed"))
        return {
            "document_id": result.document_id or "",
            "success": result.success,
            "chunks_created": getattr(result, "chunks_created", 0),
            "entities_extracted": getattr(result, "entities_extracted", 0),
            "relationships_extracted": getattr(result, "relationships_extracted", 0),
            "processing_time_ms": getattr(result, "processing_time_ms", 0),
        }

    async def _process_pdf(self, task: Task) -> Dict[str, Any]:
        # PdfProcessing: task_data may have pdf_id, markdown content, etc. If content present, run insert.
        content = task.task_data.get("content") or task.task_data.get("markdown") or task.task_data.get("text") or ""
        document_id = task.task_data.get("document_id") or str(task.task_data.get("pdf_id", ""))
        if not content:
            raise TaskProcessError("Missing content/markdown in pdf_processing task_data", TaskFailureInfo.chunking("Missing content"))
        try:
            result = await self._orchestrator.insert(content, document_id or None)
        except Exception as e:
            msg = str(e)
            if "timeout" in msg.lower():
                raise TaskProcessError(msg, TaskFailureInfo.timeout("extraction", msg))
            raise TaskProcessError(msg, TaskFailureInfo.extraction(msg))
        if not result.success:
            raise TaskProcessError(result.error or "PDF processing failed", TaskFailureInfo.extraction(result.error or "Failed"))
        return {
            "document_id": result.document_id or document_id or "",
            "success": result.success,
            "chunks_created": getattr(result, "chunks_created", 0),
            "entities_extracted": getattr(result, "entities_extracted", 0),
            "relationships_extracted": getattr(result, "relationships_extracted", 0),
            "processing_time_ms": getattr(result, "processing_time_ms", 0),
        }
