# Query endpoints (1:1 with Rust handlers/query)

from __future__ import annotations

from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from edgequake.auth import AuthContext, get_optional_auth
from edgequake.query import QueryMode

router = APIRouter(prefix="/query", tags=["Query"])


class ConversationMessage(BaseModel):
    role: str
    content: str


class QueryRequest(BaseModel):
    query: str
    mode: Optional[str] = None
    context_only: bool = False
    conversation_history: Optional[List[ConversationMessage]] = None


class SourceReference(BaseModel):
    document_id: Optional[str] = None
    chunk_id: Optional[str] = None
    score: Optional[float] = None


class QueryResponse(BaseModel):
    answer: str
    mode: str
    sources: List[SourceReference]
    stats: Dict[str, Any]


@router.post("", response_model=QueryResponse)
async def execute_query(
    request: Request,
    body: QueryRequest,
    auth: AuthContext = Depends(get_optional_auth),
) -> QueryResponse:
    """Execute RAG query (1:1 with Rust execute_query)."""
    if not (body.query or "").strip():
        raise HTTPException(status_code=400, detail="Query cannot be empty")
    state = request.app.state
    mode = (body.mode or "hybrid").lower()
    qmode = QueryMode.parse(mode) or QueryMode.HYBRID
    response = await state.orchestrator.query(
        body.query,
        mode=qmode.value,
        context_only=body.context_only,
    )
    sources = [
        SourceReference(document_id=None, chunk_id=c.id, score=c.score)
        for c in response.context.chunks[:20]
    ]
    return QueryResponse(
        answer=response.answer,
        mode=response.mode.value,
        sources=sources,
        stats={
            "chunk_count": len(response.context.chunks),
            "entity_count": len(response.context.entities),
            "relationship_count": len(response.context.relationships),
            "embedding_time_ms": response.stats.embedding_time_ms,
            "retrieval_time_ms": response.stats.retrieval_time_ms,
            "generation_time_ms": response.stats.generation_time_ms,
            "total_time_ms": response.stats.total_time_ms,
            "context_tokens": response.stats.context_tokens,
            "generated_tokens": response.stats.generated_tokens,
        },
    )


class StreamQueryRequest(BaseModel):
    query: str
    mode: Optional[str] = None


@router.post("/stream")
async def stream_query(
    request: Request,
    body: StreamQueryRequest,
    auth: AuthContext = Depends(get_optional_auth),
):
    """POST /api/v1/query/stream — Streaming query (SSE). Python runs full query then streams answer as SSE."""
    if not (body.query or "").strip():
        raise HTTPException(status_code=400, detail="Query cannot be empty")
    state = request.app.state
    mode = (body.mode or "hybrid").lower()
    qmode = QueryMode.parse(mode) or QueryMode.HYBRID

    async def sse_events():
        try:
            response = await state.orchestrator.query(
                body.query,
                mode=qmode.value,
                context_only=False,
            )
            # SSE: one event with full answer (Rust stream_query sends text chunks; we send one chunk)
            for line in response.answer.split("\n"):
                yield f"data: {line}\n"
            yield "\n"
        except Exception as e:
            yield f"data: Error: {e}\n\n"

    return StreamingResponse(
        sse_events(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
