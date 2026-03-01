# PDF document endpoints (1:1 with Rust handlers/pdf_upload)

from __future__ import annotations

import logging
import uuid
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel

from edgequake.auth import AuthContext, get_optional_auth
from edgequake.pdf import ExtractionResult, PdfExtractor

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/documents/pdf", tags=["PDF"])


class PdfContentResponse(BaseModel):
    pdf_id: str
    filename: str
    file_size_bytes: int
    content_type: str = "application/pdf"
    markdown: Optional[str] = None


class PdfOperationResponse(BaseModel):
    pdf_id: str
    success: bool
    message: str


@router.post("")
async def upload_pdf_document(
    request: Request,
    file: UploadFile = File(...),
    auth: AuthContext = Depends(get_optional_auth),
) -> Dict[str, Any]:
    """Upload PDF for extraction and RAG ingestion (1:1 with Rust upload_pdf_document)."""
    state = request.app.state
    pdf_bytes = await file.read()
    pdf_id = str(uuid.uuid4())
    extractor = getattr(state, "pdf_extractor", None) or PdfExtractor()
    result: ExtractionResult = await extractor.extract(pdf_bytes)
    if hasattr(state, "kv_storage"):
        await state.kv_storage.upsert([
            (
                f"pdf:{pdf_id}",
                {
                    "pdf_id": pdf_id,
                    "status": "completed" if result.is_complete() else "partial",
                    "page_count": result.page_count,
                    "markdown": result.markdown[:5000] if result.markdown else "",
                    "success_rate": result.success_rate(),
                },
            )
        ])
    # Ingest extracted markdown into RAG (chunk → embed → vector + graph) so query can use it
    chunk_count = None
    entity_count = None
    relationship_count = None
    if getattr(state, "orchestrator", None) and (result.markdown or "").strip():
        try:
            insert_result = await state.orchestrator.insert((result.markdown or "").strip(), pdf_id)
            chunk_count = insert_result.chunks_created if insert_result.success else None
            entity_count = insert_result.entities_extracted if insert_result.success else None
            relationship_count = insert_result.relationships_extracted if insert_result.success else None
        except Exception as e:
            logger.warning("PDF RAG ingestion failed for pdf_id=%s: %s", pdf_id, e, exc_info=True)
    return {
        "pdf_id": pdf_id,
        "status": "completed" if result.is_complete() else "partial",
        "page_count": result.page_count,
        "success_rate": result.success_rate(),
        "chunk_count": chunk_count,
        "entity_count": entity_count,
        "relationship_count": relationship_count,
    }


@router.get("")
async def list_pdfs(
    request: Request,
    auth: AuthContext = Depends(get_optional_auth),
) -> Dict[str, List[Dict[str, Any]]]:
    """List PDF documents (1:1 with Rust list_pdfs)."""
    state = request.app.state
    keys = await state.kv_storage.keys()
    pdf_keys = [k for k in keys if k.startswith("pdf:")]
    items = []
    for k in pdf_keys[:100]:
        meta = await state.kv_storage.get_by_id(k)
        if meta:
            items.append(meta)
    return {"documents": items}


@router.get("/progress/{track_id}")
async def get_pdf_progress(
    request: Request,
    track_id: str,
    auth: AuthContext = Depends(get_optional_auth),
) -> Dict[str, Any]:
    """GET /documents/pdf/progress/{track_id} — 1:1 with Rust get_pdf_progress. Stub when no pipeline state."""
    state = request.app.state
    keys = await state.kv_storage.keys()
    for k in keys:
        if not k.startswith("pdf:"):
            continue
        meta = await state.kv_storage.get_by_id(k)
        if meta and meta.get("track_id") == track_id:
            return {
                "track_id": track_id,
                "pdf_id": meta.get("pdf_id"),
                "status": meta.get("status", "completed"),
                "progress": 1.0,
            }
    raise HTTPException(
        status_code=404,
        detail="Progress not found. Upload may have completed or not yet started.",
    )


@router.post("/{pdf_id}/retry", response_model=PdfOperationResponse)
async def retry_pdf_processing(
    request: Request,
    pdf_id: str,
    auth: AuthContext = Depends(get_optional_auth),
) -> PdfOperationResponse:
    """POST /documents/pdf/{pdf_id}/retry — 1:1 with Rust retry_pdf_processing."""
    state = request.app.state
    meta = await state.kv_storage.get_by_id(f"pdf:{pdf_id}")
    if not meta:
        raise HTTPException(status_code=404, detail="PDF not found")
    await state.kv_storage.upsert([
        (f"pdf:{pdf_id}", {**meta, "status": "pending"}),
    ])
    return PdfOperationResponse(pdf_id=pdf_id, success=True, message="PDF queued for retry")


@router.delete("/{pdf_id}/cancel", response_model=PdfOperationResponse)
async def cancel_pdf_processing(
    request: Request,
    pdf_id: str,
    auth: AuthContext = Depends(get_optional_auth),
) -> PdfOperationResponse:
    """DELETE /documents/pdf/{pdf_id}/cancel — 1:1 with Rust cancel_pdf_processing."""
    state = request.app.state
    meta = await state.kv_storage.get_by_id(f"pdf:{pdf_id}")
    if not meta:
        raise HTTPException(status_code=404, detail="PDF not found")
    await state.kv_storage.upsert([
        (f"pdf:{pdf_id}", {**meta, "status": "cancelled"}),
    ])
    return PdfOperationResponse(pdf_id=pdf_id, success=True, message="PDF processing cancelled")


@router.get("/{pdf_id}/download")
async def download_pdf(
    request: Request,
    pdf_id: str,
    auth: AuthContext = Depends(get_optional_auth),
) -> Response:
    """GET /documents/pdf/{pdf_id}/download — 1:1 with Rust download_pdf. KV mode: no raw bytes stored, 404."""
    state = request.app.state
    meta = await state.kv_storage.get_by_id(f"pdf:{pdf_id}")
    if not meta:
        raise HTTPException(status_code=404, detail="PDF not found")
    raw = meta.get("raw_bytes")
    if not raw:
        raise HTTPException(
            status_code=404,
            detail="PDF binary not stored (KV mode). Use PostgreSQL storage for download.",
        )
    return Response(
        content=raw,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{meta.get("filename", "document")}.pdf"'},
    )


@router.get("/{pdf_id}/content", response_model=PdfContentResponse)
async def get_pdf_content(
    request: Request,
    pdf_id: str,
    auth: AuthContext = Depends(get_optional_auth),
) -> PdfContentResponse:
    """GET /documents/pdf/{pdf_id}/content — 1:1 with Rust get_pdf_content."""
    state = request.app.state
    meta = await state.kv_storage.get_by_id(f"pdf:{pdf_id}")
    if not meta:
        raise HTTPException(status_code=404, detail="PDF not found")
    return PdfContentResponse(
        pdf_id=pdf_id,
        filename=meta.get("filename", "document.pdf"),
        file_size_bytes=meta.get("file_size_bytes", 0),
        content_type="application/pdf",
        markdown=meta.get("markdown"),
    )


@router.get("/{pdf_id}")
async def get_pdf_status(
    request: Request,
    pdf_id: str,
    auth: AuthContext = Depends(get_optional_auth),
) -> Dict[str, Any]:
    """Get PDF status (1:1 with Rust get_pdf_status)."""
    state = request.app.state
    meta = await state.kv_storage.get_by_id(f"pdf:{pdf_id}")
    if not meta:
        raise HTTPException(status_code=404, detail="PDF not found")
    return meta


@router.delete("/{pdf_id}")
async def delete_pdf(
    request: Request,
    pdf_id: str,
    auth: AuthContext = Depends(get_optional_auth),
) -> Dict[str, Any]:
    """Delete PDF record (1:1 with Rust delete_pdf)."""
    state = request.app.state
    await state.kv_storage.delete([f"pdf:{pdf_id}"])
    return {"pdf_id": pdf_id, "deleted": True}
