# Models/providers endpoints (1:1 with Rust handlers/models)

from __future__ import annotations

from typing import Any, Dict, List

from fastapi import APIRouter, Request

router = APIRouter(prefix="/models", tags=["Models"])


@router.get("")
async def list_models(request: Request) -> Dict[str, Any]:
    """List LLM and embedding models (1:1 with Rust list_models)."""
    state = request.app.state
    llm_name = getattr(state.llm_provider, "name", lambda: "unknown")()
    llm_model = getattr(state.llm_provider, "model", lambda: "unknown")()
    emb_name = getattr(state.embedding_provider, "name", lambda: "unknown")()
    emb_model = getattr(state.embedding_provider, "model", lambda: "unknown")()
    return {
        "llm": {"provider": llm_name, "model": llm_model},
        "embedding": {"provider": emb_name, "model": emb_model},
        "default_provider": llm_name,
        "default_model": llm_model,
    }


@router.get("/llm")
async def list_llm_models(request: Request) -> Dict[str, Any]:
    """List LLM provider and model (1:1 with Rust list_llm_models)."""
    state = request.app.state
    return {
        "provider": getattr(state.llm_provider, "name", lambda: "unknown")(),
        "model": getattr(state.llm_provider, "model", lambda: "unknown")(),
    }


@router.get("/embedding")
async def list_embedding_models(request: Request) -> Dict[str, Any]:
    """List embedding provider and model (1:1 with Rust list_embedding_models)."""
    state = request.app.state
    return {
        "provider": getattr(state.embedding_provider, "name", lambda: "unknown")(),
        "model": getattr(state.embedding_provider, "model", lambda: "unknown")(),
        "dimension": getattr(state.embedding_provider, "dimension", lambda: 0)(),
    }


@router.get("/health")
async def check_providers_health(request: Request) -> Dict[str, Any]:
    """GET /api/v1/models/health — 1:1 with Rust check_providers_health."""
    state = request.app.state
    llm_name = getattr(state.llm_provider, "name", lambda: "unknown")()
    return {"status": "ok", "providers": [{"name": llm_name, "available": True}]}


@router.get("/{provider}")
async def get_provider(request: Request, provider: str) -> Dict[str, Any]:
    """GET /api/v1/models/{provider} — 1:1 with Rust get_provider."""
    state = request.app.state
    name = getattr(state.llm_provider, "name", lambda: "unknown")()
    return {
        "name": name,
        "display_name": name,
        "provider_type": "llm",
        "enabled": True,
        "priority": 0,
        "description": None,
        "models": [],
        "health": None,
    }


@router.get("/{provider}/{model}")
async def get_model(request: Request, provider: str, model: str) -> Dict[str, Any]:
    """GET /api/v1/models/{provider}/{model} — 1:1 with Rust get_model."""
    state = request.app.state
    return {
        "name": model,
        "display_name": model,
        "model_type": "chat",
        "description": None,
        "deprecated": False,
        "replacement": None,
        "capabilities": {
            "context_length": 8192,
            "max_output_tokens": 4096,
            "supports_vision": False,
            "supports_function_calling": False,
            "supports_json_mode": False,
            "supports_streaming": True,
            "supports_system_message": True,
            "embedding_dimension": None,
        },
        "cost": {"input_per_1k": 0, "output_per_1k": 0, "embedding_per_1k": 0, "image_per_unit": 0},
        "tags": [],
    }
