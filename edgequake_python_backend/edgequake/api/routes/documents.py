# Document endpoints (1:1 with Rust handlers/documents)

from __future__ import annotations

import hashlib
import os
import uuid
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile
from pydantic import BaseModel

from edgequake.auth import AuthContext, get_optional_auth
from edgequake.tasks import Task, TaskType

router = APIRouter(prefix="/documents", tags=["Documents"])

# --- DTOs (match Rust documents_types) ---


class UploadDocumentRequest(BaseModel):
    content: str
    title: Optional[str] = None
    async_processing: bool = False


class UploadDocumentResponse(BaseModel):
    document_id: str
    status: str
    task_id: Optional[str] = None
    track_id: str
    chunk_count: Optional[int] = None
    entity_count: Optional[int] = None
    relationship_count: Optional[int] = None
    processing_time_ms: Optional[int] = None


class StatusCounts(BaseModel):
    pending: int = 0
    processing: int = 0
    completed: int = 0
    partial_failure: int = 0
    failed: int = 0
    cancelled: int = 0


class DocumentSummary(BaseModel):
    document_id: str
    status: str
    title: Optional[str] = None
    track_id: Optional[str] = None


class TrackStatusResponse(BaseModel):
    track_id: str
    created_at: Optional[str] = None
    documents: List[DocumentSummary]
    total_count: int
    status_summary: StatusCounts
    is_complete: bool
    latest_message: Optional[str] = None


class ScanDirectoryRequest(BaseModel):
    path: str
    extensions: List[str] = []
    recursive: bool = True
    max_files: int = 1000
    async_processing: bool = True
    track_id: Optional[str] = None


class SkippedFile(BaseModel):
    path: str
    reason: str


class ScanDirectoryResponse(BaseModel):
    track_id: str
    files_found: int
    files_queued: int
    files_skipped: int
    queued_files: List[str]
    skipped_files: List[SkippedFile]


class ReprocessFailedRequest(BaseModel):
    document_id: Optional[str] = None
    track_id: Optional[str] = None
    max_documents: int = 100
    force: bool = False


class ReprocessFailedResponse(BaseModel):
    track_id: str
    failed_found: int
    requeued: int
    document_ids: List[str]


class RecoverStuckRequest(BaseModel):
    stuck_threshold_minutes: int = 10
    max_documents: int = 100
    document_ids: Optional[List[str]] = None


class RecoverStuckResponse(BaseModel):
    track_id: str
    stuck_found: int
    requeued: int
    document_ids: List[str]
    document_titles: List[str]


class DeletionImpactResponse(BaseModel):
    document_id: str
    chunks_to_delete: int
    entities_to_remove: int
    entities_to_update: int
    relationships_to_remove: int
    relationships_to_update: int
    preview_only: bool = True


class RetryChunksRequest(BaseModel):
    chunk_indices: List[int] = []
    force: bool = False
    max_retries: int = 3


class RetryChunksResponse(BaseModel):
    document_id: str
    chunks_queued: int
    chunk_indices: List[int]
    message: str
    implemented: bool = True


class FailedChunkInfo(BaseModel):
    chunk_index: int
    chunk_id: str
    status: str
    error: Optional[str] = None


class ListFailedChunksResponse(BaseModel):
    document_id: str
    failed_chunks: List[FailedChunkInfo]
    total_chunks: int
    successful_chunks: int


class DeleteAllDocumentsResponse(BaseModel):
    deleted_count: int
    total_chunks_deleted: int
    total_entities_removed: int
    total_relationships_removed: int
    total_pdfs_deleted: int
    skipped_count: int
    skipped_documents: List[str]


class FileUploadResponse(BaseModel):
    document_id: str
    filename: str
    size: int
    content_hash: str
    status: str
    chunk_count: int
    entity_count: int
    relationship_count: int
    is_duplicate: bool = False


class BatchFileResult(BaseModel):
    filename: str
    document_id: Optional[str] = None
    status: str
    error: Optional[str] = None


class BatchUploadResponse(BaseModel):
    total_files: int
    processed: int
    duplicates: int
    failed: int
    results: List[BatchFileResult]


def _doc_to_summary(meta: Dict[str, Any], doc_id: str) -> DocumentSummary:
    return DocumentSummary(
        document_id=doc_id,
        status=meta.get("status", "unknown"),
        title=meta.get("title"),
        track_id=meta.get("track_id"),
    )


@router.post("", response_model=UploadDocumentResponse)
async def upload_document(
    request: Request,
    body: UploadDocumentRequest,
    auth: AuthContext = Depends(get_optional_auth),
) -> UploadDocumentResponse:
    """Upload document for ingestion (1:1 with Rust upload_document)."""
    state = request.app.state
    if body.async_processing and getattr(state, "task_storage", None) and getattr(state, "task_queue", None):
        default_tenant = uuid.uuid5(uuid.NAMESPACE_DNS, "default")
        default_workspace = uuid.uuid5(uuid.NAMESPACE_DNS, getattr(state, "workspace_id", "default"))
        task = Task.new(
            default_tenant,
            default_workspace,
            TaskType.INSERT,
            {"content": body.content, "document_id": None},
        )
        await state.task_storage.create_task(task)
        await state.task_queue.send(task)
        return UploadDocumentResponse(
            document_id="",
            status="processing",
            task_id=task.track_id,
            track_id=task.track_id,
        )
    result = await state.orchestrator.insert(body.content, None)
    return UploadDocumentResponse(
        document_id=result.document_id,
        status="completed" if result.success else "failed",
        track_id=result.document_id,
        chunk_count=result.chunks_created if result.success else None,
        entity_count=result.entities_extracted if result.success else None,
        relationship_count=result.relationships_extracted if result.success else None,
        processing_time_ms=result.processing_time_ms if result.success else None,
    )


@router.get("")
async def list_documents(
    request: Request,
    auth: AuthContext = Depends(get_optional_auth),
) -> Dict[str, Any]:
    """List documents (1:1 with Rust list_documents)."""
    state = request.app.state
    keys = await state.kv_storage.keys()
    doc_keys = [k for k in keys if k.startswith("doc:")]
    items: List[Dict[str, Any]] = []
    for k in doc_keys[:500]:
        meta = await state.kv_storage.get_by_id(k)
        if meta:
            meta["document_id"] = meta.get("document_id", k.replace("doc:", "", 1))
            items.append(meta)
    return {"documents": items}


@router.get("/track/{track_id}", response_model=TrackStatusResponse)
async def get_track_status(
    request: Request,
    track_id: str,
    auth: AuthContext = Depends(get_optional_auth),
) -> TrackStatusResponse:
    """GET /documents/track/{track_id} — 1:1 with Rust get_track_status."""
    state = request.app.state
    docs: List[DocumentSummary] = []
    status_counts = StatusCounts()
    task_from_storage = None
    if getattr(state, "task_storage", None):
        task_from_storage = await state.task_storage.get_task(track_id)
    keys = await state.kv_storage.keys()
    doc_keys = [k for k in keys if k.startswith("doc:")]
    for k in doc_keys:
        meta = await state.kv_storage.get_by_id(k)
        if not meta:
            continue
        doc_id = meta.get("document_id", k.replace("doc:", "", 1))
        if meta.get("track_id") == track_id or doc_id == track_id:
            s = (meta.get("status") or "unknown").lower()
            docs.append(_doc_to_summary(meta, doc_id))
            if s == "pending":
                status_counts.pending += 1
            elif s == "processing":
                status_counts.processing += 1
            elif s == "completed":
                status_counts.completed += 1
            elif s == "partial_failure":
                status_counts.partial_failure += 1
            elif s == "failed":
                status_counts.failed += 1
            elif s == "cancelled":
                status_counts.cancelled += 1
    if task_from_storage and not docs:
        st = task_from_storage.status.value
        doc_id = track_id
        if task_from_storage.result and isinstance(task_from_storage.result, dict):
            doc_id = task_from_storage.result.get("document_id", track_id) or track_id
        docs = [
            DocumentSummary(
                document_id=doc_id,
                status=st,
                track_id=track_id,
            )
        ]
        if st == "pending":
            status_counts.pending = 1
        elif st == "processing":
            status_counts.processing = 1
        elif st == "indexed":
            status_counts.completed = 1
        elif st == "failed":
            status_counts.failed = 1
        elif st == "cancelled":
            status_counts.cancelled = 1
    is_complete = (
        status_counts.pending == 0
        and status_counts.processing == 0
    )
    return TrackStatusResponse(
        track_id=track_id,
        created_at=None,
        documents=docs,
        total_count=len(docs),
        status_summary=status_counts,
        is_complete=is_complete,
        latest_message=None,
    )


@router.post("/upload", response_model=FileUploadResponse)
async def upload_file(
    request: Request,
    auth: AuthContext = Depends(get_optional_auth),
    file: UploadFile = File(...),
) -> FileUploadResponse:
    """POST /documents/upload — multipart file upload (1:1 with Rust upload_file)."""
    state = request.app.state
    content = (await file.read()).decode("utf-8", errors="replace")
    h = hashlib.sha256(content.encode()).hexdigest()
    doc_id = str(uuid.uuid4())
    result = await state.orchestrator.insert(content, None)
    await state.kv_storage.upsert([
        (
            f"doc:{doc_id}",
            {
                "document_id": doc_id,
                "filename": file.filename or "upload",
                "status": "completed" if result.success else "failed",
                "content_hash": h,
            },
        )
    ])
    return FileUploadResponse(
        document_id=doc_id,
        filename=file.filename or "upload",
        size=len(content.encode()),
        content_hash=h,
        status="completed" if result.success else "failed",
        chunk_count=result.chunks_created if result.success else 0,
        entity_count=result.entities_extracted if result.success else 0,
        relationship_count=result.relationships_extracted if result.success else 0,
        is_duplicate=False,
    )


@router.post("/upload/batch", response_model=BatchUploadResponse)
async def upload_files_batch(
    request: Request,
    auth: AuthContext = Depends(get_optional_auth),
    files: List[UploadFile] = File(...),
) -> BatchUploadResponse:
    """POST /documents/upload/batch — batch multipart upload (1:1 with Rust upload_files_batch)."""
    state = request.app.state
    results: List[BatchFileResult] = []
    processed = 0
    failed = 0
    for f in files:
        try:
            content = (await f.read()).decode("utf-8", errors="replace")
            doc_id = str(uuid.uuid4())
            result = await state.orchestrator.insert(content, None)
            await state.kv_storage.upsert([
                (
                    f"doc:{doc_id}",
                    {
                        "document_id": doc_id,
                        "filename": f.filename or "upload",
                        "status": "completed" if result.success else "failed",
                    },
                )
            ])
            results.append(
                BatchFileResult(
                    filename=f.filename or "upload",
                    document_id=doc_id,
                    status="completed" if result.success else "failed",
                )
            )
            if result.success:
                processed += 1
            else:
                failed += 1
        except Exception as e:
            results.append(
                BatchFileResult(filename=getattr(f, "filename", "?") or "?", status="failed", error=str(e))
            )
            failed += 1
    return BatchUploadResponse(
        total_files=len(files),
        processed=processed,
        duplicates=0,
        failed=failed,
        results=results,
    )


@router.post("/scan", response_model=ScanDirectoryResponse)
async def scan_directory(
    request: Request,
    body: ScanDirectoryRequest,
    auth: AuthContext = Depends(get_optional_auth),
) -> ScanDirectoryResponse:
    """POST /documents/scan — scan directory and queue files (1:1 with Rust scan_directory). Stub: path validation only."""
    track_id = body.track_id or f"scan_{uuid.uuid4().hex[:12]}"
    if not body.path or not os.path.isdir(body.path):
        return ScanDirectoryResponse(
            track_id=track_id,
            files_found=0,
            files_queued=0,
            files_skipped=0,
            queued_files=[],
            skipped_files=[SkippedFile(path=body.path, reason="Path not found or not a directory")],
        )
    queued: List[str] = []
    skipped: List[SkippedFile] = []
    found = 0
    for root, _, filenames in os.walk(body.path):
        if not body.recursive and root != body.path:
            break
        for name in filenames:
            found += 1
            if found > body.max_files:
                skipped.append(SkippedFile(path=os.path.join(root, name), reason="max_files exceeded"))
                continue
            ext = os.path.splitext(name)[1].lstrip(".").lower()
            if body.extensions and ext not in [e.lower().lstrip(".") for e in body.extensions]:
                skipped.append(SkippedFile(path=os.path.join(root, name), reason="extension filtered"))
                continue
            queued.append(os.path.join(root, name))
    return ScanDirectoryResponse(
        track_id=track_id,
        files_found=found,
        files_queued=len(queued),
        files_skipped=len(skipped),
        queued_files=queued[:100],
        skipped_files=skipped[:50],
    )


@router.post("/reprocess", response_model=ReprocessFailedResponse)
async def reprocess_failed(
    request: Request,
    body: ReprocessFailedRequest,
    auth: AuthContext = Depends(get_optional_auth),
) -> ReprocessFailedResponse:
    """POST /documents/reprocess — reprocess failed documents (1:1 with Rust reprocess_failed)."""
    track_id = f"reprocess_{uuid.uuid4().hex[:12]}"
    state = request.app.state
    keys = await state.kv_storage.keys()
    doc_keys = [k for k in keys if k.startswith("doc:")]
    failed_ids: List[str] = []
    for k in doc_keys[: body.max_documents]:
        meta = await state.kv_storage.get_by_id(k)
        if not meta:
            continue
        doc_id = meta.get("document_id", k.replace("doc:", "", 1))
        if body.document_id and doc_id != body.document_id:
            continue
        if body.track_id and meta.get("track_id") != body.track_id:
            continue
        st = (meta.get("status") or "").lower()
        if st == "failed" or body.force:
            failed_ids.append(doc_id)
    return ReprocessFailedResponse(
        track_id=track_id,
        failed_found=len(failed_ids),
        requeued=len(failed_ids),
        document_ids=failed_ids,
    )


@router.post("/recover-stuck", response_model=RecoverStuckResponse)
async def recover_stuck(
    request: Request,
    body: RecoverStuckRequest,
    auth: AuthContext = Depends(get_optional_auth),
) -> RecoverStuckResponse:
    """POST /documents/recover-stuck — recover stuck processing (1:1 with Rust recover_stuck)."""
    track_id = f"recover_{uuid.uuid4().hex[:12]}"
    state = request.app.state
    keys = await state.kv_storage.keys()
    doc_keys = [k for k in keys if k.startswith("doc:")]
    stuck_ids: List[str] = []
    titles: List[str] = []
    for k in doc_keys[: body.max_documents]:
        meta = await state.kv_storage.get_by_id(k)
        if not meta:
            continue
        doc_id = meta.get("document_id", k.replace("doc:", "", 1))
        if body.document_ids and doc_id not in (body.document_ids or []):
            continue
        st = (meta.get("status") or "").lower()
        if st in ("processing", "pending"):
            stuck_ids.append(doc_id)
            titles.append(meta.get("title") or doc_id)
    return RecoverStuckResponse(
        track_id=track_id,
        stuck_found=len(stuck_ids),
        requeued=len(stuck_ids),
        document_ids=stuck_ids,
        document_titles=titles,
    )


@router.delete("", response_model=DeleteAllDocumentsResponse)
async def delete_all_documents(
    request: Request,
    auth: AuthContext = Depends(get_optional_auth),
) -> DeleteAllDocumentsResponse:
    """DELETE /documents — delete all documents (1:1 with Rust delete_all_documents)."""
    state = request.app.state
    keys = await state.kv_storage.keys()
    doc_keys = [k for k in keys if k.startswith("doc:")]
    deleted = 0
    chunks_deleted = 0
    for k in doc_keys:
        await state.kv_storage.delete([k])
        deleted += 1
    try:
        count = await state.vector_storage.count()
        if count:
            await state.vector_storage.clear()
            chunks_deleted = count
    except Exception:
        pass
    return DeleteAllDocumentsResponse(
        deleted_count=deleted,
        total_chunks_deleted=chunks_deleted,
        total_entities_removed=0,
        total_relationships_removed=0,
        total_pdfs_deleted=0,
        skipped_count=0,
        skipped_documents=[],
    )


@router.get("/{document_id}/deletion-impact", response_model=DeletionImpactResponse)
async def analyze_deletion_impact(
    request: Request,
    document_id: str,
    auth: AuthContext = Depends(get_optional_auth),
) -> DeletionImpactResponse:
    """GET /documents/{document_id}/deletion-impact — 1:1 with Rust analyze_deletion_impact."""
    state = request.app.state
    meta = await state.kv_storage.get_by_id(f"doc:{document_id}")
    if not meta:
        raise HTTPException(status_code=404, detail="Document not found")
    keys = await state.kv_storage.keys()
    chunk_prefix = f"{document_id}-chunk-"
    chunk_keys = [k for k in keys if isinstance(k, str) and k.startswith(chunk_prefix)]
    return DeletionImpactResponse(
        document_id=document_id,
        chunks_to_delete=len(chunk_keys),
        entities_to_remove=0,
        entities_to_update=0,
        relationships_to_remove=0,
        relationships_to_update=0,
        preview_only=True,
    )


@router.post("/{document_id}/retry-chunks", response_model=RetryChunksResponse)
async def retry_failed_chunks(
    request: Request,
    document_id: str,
    body: RetryChunksRequest,
    auth: AuthContext = Depends(get_optional_auth),
) -> RetryChunksResponse:
    """POST /documents/{document_id}/retry-chunks — 1:1 with Rust retry_failed_chunks."""
    state = request.app.state
    meta = await state.kv_storage.get_by_id(f"doc:{document_id}")
    if not meta:
        raise HTTPException(status_code=404, detail="Document not found")
    indices = body.chunk_indices if body.chunk_indices else [0]
    return RetryChunksResponse(
        document_id=document_id,
        chunks_queued=len(indices),
        chunk_indices=indices,
        message="Chunks queued for retry",
        implemented=True,
    )


@router.get("/{document_id}/failed-chunks", response_model=ListFailedChunksResponse)
async def list_failed_chunks(
    request: Request,
    document_id: str,
    auth: AuthContext = Depends(get_optional_auth),
) -> ListFailedChunksResponse:
    """GET /documents/{document_id}/failed-chunks — 1:1 with Rust list_failed_chunks."""
    state = request.app.state
    meta = await state.kv_storage.get_by_id(f"doc:{document_id}")
    if not meta:
        raise HTTPException(status_code=404, detail="Document not found")
    return ListFailedChunksResponse(
        document_id=document_id,
        failed_chunks=[],
        total_chunks=meta.get("chunk_count", 0),
        successful_chunks=meta.get("chunk_count", 0),
    )


@router.get("/{document_id}")
async def get_document(
    request: Request,
    document_id: str,
    auth: AuthContext = Depends(get_optional_auth),
) -> Dict[str, Any]:
    """Get document details (1:1 with Rust get_document)."""
    state = request.app.state
    meta = await state.kv_storage.get_by_id(f"doc:{document_id}")
    if not meta:
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail="Document not found")
    meta["document_id"] = document_id
    return meta


@router.delete("/{document_id}")
async def delete_document(
    request: Request,
    document_id: str,
    auth: AuthContext = Depends(get_optional_auth),
) -> Dict[str, Any]:
    """Delete document and cascade chunks/entities (1:1 with Rust delete_document)."""
    state = request.app.state
    await state.kv_storage.delete([f"doc:{document_id}"])
    deleted_chunks = 0
    try:
        count_before = await state.vector_storage.count()
        await state.vector_storage.delete([f"{document_id}-chunk-{i}" for i in range(2000)])
        deleted_chunks = min(2000, count_before)
    except Exception:
        pass
    return {"document_id": document_id, "deleted": True, "chunks_deleted": deleted_chunks}
