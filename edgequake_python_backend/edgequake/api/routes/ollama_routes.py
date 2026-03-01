# Ollama API emulation (1:1 with Rust handlers/ollama)

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any, List, Optional

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from edgequake.query import QueryMode

router = APIRouter(tags=["Ollama Emulation"])

OLLAMA_MODEL_NAME = "edgequake"
OLLAMA_MODEL_TAG = "latest"
OLLAMA_API_VERSION = "0.9.3"
OLLAMA_MODEL_SIZE = 7_000_000_000
OLLAMA_MODEL_DIGEST = "sha256:edgequake-rag-v1"


def _model_name() -> str:
    return f"{OLLAMA_MODEL_NAME}:{OLLAMA_MODEL_TAG}"


def _current_timestamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def _estimate_tokens(text: str) -> int:
    return max(1, len(text) // 4)


# ----- Query mode from prompt (Rust OllamaSearchMode) -----
OLLAMA_PREFIXES = [
    ("/localcontext ", "local", True),
    ("/globalcontext ", "global", True),
    ("/naivecontext ", "naive", True),
    ("/hybridcontext ", "hybrid", True),
    ("/mixcontext ", "mix", True),
    ("/context ", "mix", True),
    ("/local ", "local", False),
    ("/global ", "global", False),
    ("/naive ", "naive", False),
    ("/hybrid ", "hybrid", False),
    ("/mix ", "mix", False),
    ("/bypass ", "bypass", False),
]


def _parse_query_mode(query: str) -> tuple[str, str, bool]:
    """Return (cleaned_query, mode, context_only)."""
    for prefix, mode, context_only in OLLAMA_PREFIXES:
        if query.startswith(prefix):
            return query[len(prefix) :].strip(), mode, context_only
    return query.strip(), "hybrid", False


def _to_query_mode(mode: str) -> QueryMode:
    m = (mode or "hybrid").lower()
    parsed = QueryMode.parse(m)
    return parsed if parsed is not None else QueryMode.HYBRID


# ----- DTOs -----
class OllamaVersionResponse(BaseModel):
    version: str


class OllamaModelDetails(BaseModel):
    parent_model: str = ""
    format: str = "gguf"
    family: str = OLLAMA_MODEL_NAME
    families: List[str]
    parameter_size: str = "7B"
    quantization_level: str = "Q4_0"


class OllamaModel(BaseModel):
    name: str
    model: str
    size: int
    digest: str
    modified_at: str
    details: OllamaModelDetails


class OllamaTagsResponse(BaseModel):
    models: List[OllamaModel]


class OllamaRunningModel(BaseModel):
    name: str
    model: str
    size: int
    digest: str
    details: OllamaModelDetails
    expires_at: str
    size_vram: int


class OllamaPsResponse(BaseModel):
    models: List[OllamaRunningModel]


class OllamaGenerateRequest(BaseModel):
    model: str
    prompt: str
    stream: bool = False
    system: Optional[str] = None
    options: Optional[Any] = None


class OllamaMessage(BaseModel):
    role: str
    content: str
    images: Optional[List[str]] = None


class OllamaChatRequest(BaseModel):
    model: str
    messages: List[OllamaMessage]
    stream: bool = False


# ----- Handlers -----
@router.get("/version", response_model=OllamaVersionResponse)
async def ollama_version() -> OllamaVersionResponse:
    """GET /api/version — Ollama API version."""
    return OllamaVersionResponse(version=OLLAMA_API_VERSION)


@router.get("/tags", response_model=OllamaTagsResponse)
async def ollama_tags() -> OllamaTagsResponse:
    """GET /api/tags — List available models."""
    model = OllamaModel(
        name=_model_name(),
        model=_model_name(),
        size=OLLAMA_MODEL_SIZE,
        digest=OLLAMA_MODEL_DIGEST,
        modified_at=_current_timestamp(),
        details=OllamaModelDetails(families=[OLLAMA_MODEL_NAME]),
    )
    return OllamaTagsResponse(models=[model])


@router.get("/ps", response_model=OllamaPsResponse)
async def ollama_ps() -> OllamaPsResponse:
    """GET /api/ps — List running models."""
    m = OllamaRunningModel(
        name=_model_name(),
        model=_model_name(),
        size=OLLAMA_MODEL_SIZE,
        digest=OLLAMA_MODEL_DIGEST,
        details=OllamaModelDetails(families=["llama"]),
        expires_at="2050-12-31T23:59:59Z",
        size_vram=OLLAMA_MODEL_SIZE,
    )
    return OllamaPsResponse(models=[m])


async def _generate_stream(request: Request, prompt: str, mode: str, context_only: bool) -> StreamingResponse:
    """Stream generate response as NDJSON."""
    state = request.app.state
    model = _model_name()
    start = datetime.now(timezone.utc)

    async def gen() -> Any:
        try:
            qmode = _to_query_mode(mode)
            response = await state.orchestrator.query(
                prompt,
                mode=qmode.value,
                context_only=context_only,
            )
            elapsed_ns = int((datetime.now(timezone.utc) - start).total_seconds() * 1e9)
            prompt_tokens = _estimate_tokens(prompt)
            completion_tokens = _estimate_tokens(response.answer)
            # Content chunk
            yield json.dumps({
                "model": model,
                "created_at": _current_timestamp(),
                "response": response.answer,
                "done": False,
            }) + "\n"
            # Final chunk
            yield json.dumps({
                "model": model,
                "created_at": _current_timestamp(),
                "response": "",
                "done": True,
                "done_reason": "stop",
                "context": [],
                "total_duration": elapsed_ns,
                "load_duration": 0,
                "prompt_eval_count": prompt_tokens,
                "prompt_eval_duration": elapsed_ns // 4,
                "eval_count": completion_tokens,
                "eval_duration": (elapsed_ns * 3) // 4,
            }) + "\n"
        except Exception as e:
            yield json.dumps({
                "model": model,
                "created_at": _current_timestamp(),
                "response": f"Error: {e}",
                "done": True,
                "done_reason": "error",
            }) + "\n"

    return StreamingResponse(
        gen(),
        media_type="application/x-ndjson",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.post("/generate")
async def ollama_generate(request: Request, body: OllamaGenerateRequest):
    """POST /api/generate — Generate completion (stream or JSON)."""
    cleaned, mode, context_only = _parse_query_mode(body.prompt)
    if not cleaned.strip():
        raise HTTPException(status_code=400, detail="Prompt cannot be empty")
    if body.stream:
        return await _generate_stream(request, cleaned, mode, context_only)
    state = request.app.state
    qmode = _to_query_mode(mode)
    response = await state.orchestrator.query(
        cleaned,
        mode=qmode.value,
        context_only=context_only,
    )
    # Non-streaming JSON response
    from fastapi.responses import JSONResponse
    return JSONResponse(content={
        "model": _model_name(),
        "created_at": _current_timestamp(),
        "response": response.answer,
        "done": True,
        "done_reason": "stop",
        "context": [],
        "total_duration": 0,
        "load_duration": 0,
        "prompt_eval_count": _estimate_tokens(body.prompt),
        "prompt_eval_duration": 0,
        "eval_count": _estimate_tokens(response.answer),
        "eval_duration": 0,
    })


async def _chat_stream(request: Request, messages: List[OllamaMessage], cleaned: str, mode: str, context_only: bool) -> StreamingResponse:
    """Stream chat response as NDJSON."""
    state = request.app.state
    model = _model_name()
    start = datetime.now(timezone.utc)

    async def gen() -> Any:
        try:
            qmode = _to_query_mode(mode)
            response = await state.orchestrator.query(
                cleaned,
                mode=qmode.value,
                context_only=context_only,
            )
            elapsed_ns = int((datetime.now(timezone.utc) - start).total_seconds() * 1e9)
            prompt_tokens = _estimate_tokens(cleaned)
            completion_tokens = _estimate_tokens(response.answer)
            yield json.dumps({
                "model": model,
                "created_at": _current_timestamp(),
                "message": {"role": "assistant", "content": response.answer, "images": None},
                "done": False,
            }) + "\n"
            yield json.dumps({
                "model": model,
                "created_at": _current_timestamp(),
                "message": {"role": "assistant", "content": "", "images": None},
                "done": True,
                "done_reason": "stop",
                "total_duration": elapsed_ns,
                "load_duration": 0,
                "prompt_eval_count": prompt_tokens,
                "prompt_eval_duration": elapsed_ns // 4,
                "eval_count": completion_tokens,
                "eval_duration": (elapsed_ns * 3) // 4,
            }) + "\n"
        except Exception as e:
            yield json.dumps({
                "model": model,
                "created_at": _current_timestamp(),
                "message": {"role": "assistant", "content": f"Error: {e}", "images": None},
                "done": True,
                "done_reason": "error",
            }) + "\n"

    return StreamingResponse(
        gen(),
        media_type="application/x-ndjson",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.post("/chat")
async def ollama_chat(request: Request, body: OllamaChatRequest):
    """POST /api/chat — Chat completion (stream or JSON)."""
    if not body.messages:
        raise HTTPException(status_code=400, detail="No messages provided")
    last_user = None
    for m in reversed(body.messages):
        if m.role == "user":
            last_user = m.content
            break
    if not last_user:
        raise HTTPException(status_code=400, detail="No user message found")
    cleaned, mode, context_only = _parse_query_mode(last_user)
    if body.stream:
        return await _chat_stream(request, body.messages, cleaned, mode, context_only)
    state = request.app.state
    qmode = _to_query_mode(mode)
    response = await state.orchestrator.query(
        cleaned,
        mode=qmode.value,
        context_only=context_only,
    )
    from fastapi.responses import JSONResponse
    return JSONResponse(content={
        "model": _model_name(),
        "created_at": _current_timestamp(),
        "message": {"role": "assistant", "content": response.answer, "images": None},
        "done": True,
        "done_reason": "stop",
        "total_duration": 0,
        "load_duration": 0,
        "prompt_eval_count": _estimate_tokens(cleaned),
        "prompt_eval_duration": 0,
        "eval_count": _estimate_tokens(response.answer),
        "eval_duration": 0,
    })
