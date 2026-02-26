# FastAPI application (1:1 with Rust edgequake-api)

from __future__ import annotations

from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI

from edgequake import __version__
from edgequake.audit import AuditLogMiddleware, AuditLogger
from edgequake.rate_limiter import RateLimitMiddleware, RateLimitConfig

from .state import AppState, create_app_state
from .routes import (
    health_router,
    documents_router,
    query_router,
    graph_router,
    pdf_router,
    models_router,
    workspaces_router,
    tasks_router,
    auth_router,
    users_router,
    api_keys_router,
    tenants_router,
    lineage_router,
    websocket_router,
    metrics_router,
    ollama_router,
    chat_router,
    conversations_router,
    messages_router,
    folders_router,
    shared_router,
    pipeline_router,
    costs_router,
    chunks_router,
    provenance_router,
    settings_router,
)
from edgequake.auth import (
    PasswordService,
    RbacService,
    create_jwt_service_from_env,
)
from edgequake.auth.error import AuthError
from edgequake.workspaces import InMemoryWorkspaceService
from fastapi import Request
from fastapi.exceptions import HTTPException
from fastapi.responses import JSONResponse

# Status code -> Rust ApiError code (1:1 with error.rs)
HTTP_STATUS_TO_CODE = {
    400: "BAD_REQUEST",
    401: "UNAUTHORIZED",
    403: "FORBIDDEN",
    404: "NOT_FOUND",
    409: "CONFLICT",
    422: "VALIDATION_ERROR",
    429: "RATE_LIMITED",
    503: "SERVICE_UNAVAILABLE",
    504: "GATEWAY_TIMEOUT",
}


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Create app state on startup, cleanup on shutdown."""
    state = await create_app_state(storage_mode="memory", workspace_id="default", use_task_queue=True)
    app.state.kv_storage = state.kv_storage
    app.state.vector_storage = state.vector_storage
    app.state.graph_storage = state.graph_storage
    app.state.llm_provider = state.llm_provider
    app.state.embedding_provider = state.embedding_provider
    app.state.orchestrator = state.orchestrator
    app.state.task_storage = state.task_storage
    app.state.task_queue = state.task_queue
    app.state.worker_pool = state.worker_pool
    app.state.storage_mode = state.storage_mode
    if state.worker_pool:
        state.worker_pool.start()
    app.state.workspace_id = state.workspace_id
    app.state.pdf_extractor = state.pdf_extractor
    # Phase 2: Auth and workspaces
    app.state.jwt_service = create_jwt_service_from_env()
    app.state.password_service = PasswordService()
    app.state.rbac_service = RbacService()
    app.state.workspace_service = InMemoryWorkspaceService()
    app.state.audit_logger = AuditLogger()
    app.state.audit_logger.start()
    yield
    # Shutdown: audit logger, worker pool, then storage
    if getattr(app.state, "audit_logger", None):
        try:
            await app.state.audit_logger.shutdown()
        except Exception:
            pass
    if getattr(app.state, "worker_pool", None):
        try:
            await app.state.worker_pool.shutdown()
        except Exception:
            pass
    try:
        await app.state.kv_storage.finalize()
    except Exception:
        pass
    try:
        await app.state.vector_storage.finalize()
    except Exception:
        pass
    try:
        await app.state.graph_storage.finalize()
    except Exception:
        pass


def _auth_error_handler(request: Request, exc: AuthError) -> JSONResponse:
    """Return AuthError as JSON with same format and status as Rust IntoResponse."""
    body = exc.to_response()
    content: dict = {"error": body.error, "message": body.message}
    if body.details is not None:
        content["details"] = body.details
    return JSONResponse(status_code=exc.status_code(), content=content)


def _http_exception_handler(request: Request, exc: HTTPException) -> JSONResponse:
    """Return HTTPException as Rust-style ErrorResponse: code, message, details (1:1 with error.rs)."""
    code = HTTP_STATUS_TO_CODE.get(exc.status_code, "INTERNAL_ERROR")
    message = exc.detail if isinstance(exc.detail, str) else str(exc.detail)
    content: dict = {"code": code, "message": message}
    if isinstance(exc.detail, dict) and "details" in exc.detail:
        content["details"] = exc.detail["details"]
    elif not isinstance(exc.detail, str) and exc.detail is not None:
        content["details"] = exc.detail
    return JSONResponse(status_code=exc.status_code, content=content)


def create_app() -> FastAPI:
    """Create the EdgeQuake FastAPI application (1:1 with Rust create_router + server)."""
    app = FastAPI(
        title="EdgeQuake API",
        description="RAG backend — Python port (1:1 with Rust Axum server)",
        version=__version__,
        lifespan=lifespan,
    )
    app.add_middleware(AuditLogMiddleware)
    app.add_middleware(RateLimitMiddleware, config=RateLimitConfig.new(120, 60))  # 120 req/min, 1 min window (1:1 Rust)

    app.add_exception_handler(AuthError, _auth_error_handler)
    app.add_exception_handler(HTTPException, _http_exception_handler)

    @app.get("/", tags=["Root"])
    def root() -> dict:
        """Root: links to health and API docs."""
        return {
            "message": "EdgeQuake API",
            "docs": "/docs",
            "health": "/health",
            "openapi": "/openapi.json",
        }

    app.include_router(health_router)
    app.include_router(websocket_router)
    app.include_router(metrics_router)
    app.include_router(ollama_router, prefix="/api")
    app.include_router(auth_router, prefix="/api/v1")
    app.include_router(users_router, prefix="/api/v1")
    app.include_router(api_keys_router, prefix="/api/v1")
    app.include_router(tenants_router, prefix="/api/v1")
    app.include_router(workspaces_router, prefix="/api/v1")
    app.include_router(documents_router, prefix="/api/v1")
    app.include_router(query_router, prefix="/api/v1")
    app.include_router(graph_router, prefix="/api/v1")
    app.include_router(pdf_router, prefix="/api/v1")
    app.include_router(models_router, prefix="/api/v1")
    app.include_router(tasks_router, prefix="/api/v1")
    app.include_router(lineage_router, prefix="/api/v1")
    app.include_router(chat_router, prefix="/api/v1")
    app.include_router(conversations_router, prefix="/api/v1")
    app.include_router(messages_router, prefix="/api/v1")
    app.include_router(folders_router, prefix="/api/v1")
    app.include_router(shared_router, prefix="/api/v1")
    app.include_router(pipeline_router, prefix="/api/v1")
    app.include_router(costs_router, prefix="/api/v1")
    app.include_router(chunks_router, prefix="/api/v1")
    app.include_router(provenance_router, prefix="/api/v1")
    app.include_router(settings_router, prefix="/api/v1")

    return app
