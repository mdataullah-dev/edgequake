# Health endpoints (1:1 with Rust handlers/health and health_types)

from __future__ import annotations

from typing import Any, Dict, Optional

from fastapi import APIRouter, Request
from fastapi.responses import PlainTextResponse

from edgequake import __version__

router = APIRouter(tags=["Health"])


def _get_llm_name(state: Any) -> Optional[str]:
    if not getattr(state, "llm_provider", None):
        return None
    return getattr(state.llm_provider, "name", lambda: "unknown")()


def _get_providers(state: Any) -> Optional[Dict[str, Any]]:
    """Build providers object (1:1 with Rust ProvidersHealth) when both LLM and embedding exist."""
    if not getattr(state, "llm_provider", None) or not getattr(state, "embedding_provider", None):
        return None
    return {
        "llm": {
            "name": getattr(state.llm_provider, "name", lambda: "unknown")(),
            "model": getattr(state.llm_provider, "model", lambda: "unknown")(),
        },
        "embedding": {
            "name": getattr(state.embedding_provider, "name", lambda: "unknown")(),
            "model": getattr(state.embedding_provider, "model", lambda: "unknown")(),
            "dimension": getattr(state.embedding_provider, "dimension", lambda: 0)(),
        },
    }


@router.get("/health")
async def health_check(request: Request) -> Dict[str, Any]:
    """Deep health with component status (1:1 with Rust health_check + HealthResponse)."""
    state = request.app.state
    components: Dict[str, bool] = {
        "kv_storage": True,
        "vector_storage": True,
        "graph_storage": True,
        "llm_provider": True,
    }
    try:
        await state.kv_storage.count()
    except Exception:
        components["kv_storage"] = False
    try:
        await state.vector_storage.count()
    except Exception:
        components["vector_storage"] = False
    try:
        await state.graph_storage.node_count()
    except Exception:
        components["graph_storage"] = False

    resp: Dict[str, Any] = {
        "status": "healthy",
        "version": __version__,
        "storage_mode": getattr(state, "storage_mode", "memory"),
        "workspace_id": getattr(state, "workspace_id", "default"),
        "components": components,
    }
    llm_name = _get_llm_name(state)
    if llm_name is not None:
        resp["llm_provider_name"] = llm_name
    providers = _get_providers(state)
    if providers is not None:
        resp["providers"] = providers
    # Schema health (PostgreSQL only; omit when None — 1:1 Rust skip_serializing_if)
    # pdf_storage_enabled: omit when not set (Rust Option<bool>)
    if getattr(state, "pdf_storage", None) is not None:
        resp["pdf_storage_enabled"] = True
    return resp


@router.get("/ready", response_class=PlainTextResponse)
async def readiness_check() -> str:
    """K8s readiness probe (1:1 with Rust — plain text OK)."""
    return "OK"


@router.get("/live", response_class=PlainTextResponse)
async def liveness_check() -> str:
    """K8s liveness probe (1:1 with Rust — plain text OK)."""
    return "OK"
