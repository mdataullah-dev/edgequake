# Chat completions (1:1 with Rust handlers/chat)

from __future__ import annotations

import json
import uuid
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from edgequake.auth import AuthContext, get_optional_auth
from edgequake.query import QueryMode

router = APIRouter(prefix="/chat", tags=["Chat"])


class ChatCompletionRequest(BaseModel):
    conversation_id: Optional[str] = None
    message: str
    mode: Optional[str] = None
    stream: bool = True
    max_tokens: Optional[int] = None
    temperature: Optional[float] = None
    top_k: Optional[int] = None
    parent_id: Optional[str] = None
    provider: Optional[str] = None
    model: Optional[str] = None


class SourceReference(BaseModel):
    document_id: Optional[str] = None
    chunk_id: Optional[str] = None
    score: Optional[float] = None


@router.post("/completions")
async def chat_completions(
    request: Request,
    body: ChatCompletionRequest,
    auth: AuthContext = Depends(get_optional_auth),
):
    """POST /api/v1/chat/completions — Non-streaming chat completion."""
    if not (body.message or "").strip():
        raise HTTPException(status_code=400, detail="Message cannot be empty")
    state = request.app.state
    mode = (body.mode or "hybrid").lower()
    qmode = QueryMode.parse(mode) or QueryMode.HYBRID
    response = await state.orchestrator.query(
        body.message,
        mode=qmode.value,
        context_only=False,
    )
    conv_id = body.conversation_id or str(uuid.uuid4())
    user_msg_id = str(uuid.uuid4())
    assistant_msg_id = str(uuid.uuid4())
    sources = [
        SourceReference(document_id=None, chunk_id=c.id, score=c.score)
        for c in response.context.chunks[:20]
    ]
    return {
        "conversation_id": conv_id,
        "user_message_id": user_msg_id,
        "assistant_message_id": assistant_msg_id,
        "content": response.answer,
        "mode": response.mode.value,
        "sources": [s.model_dump() for s in sources],
        "stats": {
            "chunk_count": len(response.context.chunks),
            "entity_count": len(response.context.entities),
            "relationship_count": len(response.context.relationships),
        },
        "tokens_used": 0,
        "duration_ms": 0,
        "llm_provider": None,
        "llm_model": None,
    }


@router.post("/completions/stream")
async def chat_completions_stream(
    request: Request,
    body: ChatCompletionRequest,
    auth: AuthContext = Depends(get_optional_auth),
):
    """POST /api/v1/chat/completions/stream — Streaming chat completion (SSE)."""
    if not (body.message or "").strip():
        raise HTTPException(status_code=400, detail="Message cannot be empty")
    state = request.app.state
    mode = (body.mode or "hybrid").lower()
    qmode = QueryMode.parse(mode) or QueryMode.HYBRID
    conv_id = body.conversation_id or str(uuid.uuid4())
    user_msg_id = str(uuid.uuid4())
    assistant_msg_id = str(uuid.uuid4())

    async def sse_events():
        try:
            # Event: conversation created
            yield f"data: {json.dumps({'type': 'conversation', 'conversation_id': conv_id, 'user_message_id': user_msg_id})}\n\n"
            response = await state.orchestrator.query(
                body.message,
                mode=qmode.value,
                context_only=False,
            )
            sources = [
                {"document_id": None, "chunk_id": c.id, "score": c.score}
                for c in response.context.chunks[:20]
            ]
            yield f"data: {json.dumps({'type': 'context', 'sources': sources})}\n\n"
            # Token event(s): send full content as one chunk (no token stream in Python)
            yield f"data: {json.dumps({'type': 'token', 'content': response.answer})}\n\n"
            yield f"data: {json.dumps({'type': 'done', 'assistant_message_id': assistant_msg_id, 'tokens_used': 0, 'duration_ms': 0})}\n\n"
        except Exception as e:
            yield f"data: {json.dumps({'type': 'error', 'message': str(e), 'code': 'internal'})}\n\n"

    return StreamingResponse(
        sse_events(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
