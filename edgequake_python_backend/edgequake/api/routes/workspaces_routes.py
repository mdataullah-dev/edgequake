# Workspace endpoints (1:1 with Rust: CRUD under tenants + by-id + stats)

from __future__ import annotations

from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel

from edgequake.auth.dependency import CurrentUser, get_current_user
from edgequake.workspaces import InMemoryWorkspaceService, WorkspaceRecord
from edgequake.workspaces.memory_service import WorkspaceServiceError

# Router with no prefix; paths are full so that under prefix=/api/v1 we get /api/v1/tenants/... and /api/v1/workspaces/...
router = APIRouter(tags=["Workspaces"])


# --- Request/Response DTOs (match Rust workspaces_types.rs) ---

class CreateWorkspaceApiRequest(BaseModel):
    name: str
    slug: Optional[str] = None
    description: Optional[str] = None
    max_documents: Optional[int] = None
    llm_model: Optional[str] = None
    llm_provider: Optional[str] = None
    embedding_model: Optional[str] = None
    embedding_provider: Optional[str] = None
    embedding_dimension: Optional[int] = None


class UpdateWorkspaceApiRequest(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    is_active: Optional[bool] = None
    max_documents: Optional[int] = None
    llm_model: Optional[str] = None
    llm_provider: Optional[str] = None
    embedding_model: Optional[str] = None
    embedding_provider: Optional[str] = None
    embedding_dimension: Optional[int] = None


class WorkspaceResponse(BaseModel):
    id: str
    tenant_id: str
    name: str
    slug: str
    description: Optional[str] = None
    is_active: bool
    max_documents: Optional[int] = None
    llm_model: str
    llm_provider: str
    llm_full_id: str
    embedding_model: str
    embedding_provider: str
    embedding_dimension: int
    embedding_full_id: str
    created_at: str
    updated_at: str


class WorkspaceListResponse(BaseModel):
    items: list[WorkspaceResponse]
    total: int
    offset: int
    limit: int


class WorkspaceStatsResponse(BaseModel):
    workspace_id: str
    document_count: int
    entity_count: int
    relationship_count: int
    chunk_count: int
    embedding_count: int
    storage_bytes: int


def _workspace_to_response(ws: WorkspaceRecord) -> WorkspaceResponse:
    return WorkspaceResponse(
        id=str(ws.workspace_id),
        tenant_id=str(ws.tenant_id),
        name=ws.name,
        slug=ws.slug,
        description=ws.description,
        is_active=ws.is_active,
        max_documents=ws.max_documents,
        llm_model=ws.llm_model,
        llm_provider=ws.llm_provider,
        llm_full_id=ws.llm_full_id(),
        embedding_model=ws.embedding_model,
        embedding_provider=ws.embedding_provider,
        embedding_dimension=ws.embedding_dimension,
        embedding_full_id=ws.embedding_full_id(),
        created_at=ws.created_at.strftime("%Y-%m-%dT%H:%M:%SZ"),
        updated_at=ws.updated_at.strftime("%Y-%m-%dT%H:%M:%SZ"),
    )


@router.post("/tenants/{tenant_id}/workspaces", response_model=WorkspaceResponse, status_code=201)
async def create_workspace(
    request: Request,
    tenant_id: UUID,
    body: CreateWorkspaceApiRequest,
    current_user: CurrentUser = Depends(get_current_user),
) -> WorkspaceResponse:
    """POST /api/v1/tenants/{tenant_id}/workspaces — 1:1 with Rust create_workspace."""
    svc: InMemoryWorkspaceService = request.app.state.workspace_service
    try:
        ws = await svc.create_workspace(
            tenant_id,
            name=body.name,
            slug=body.slug,
            description=body.description,
            max_documents=body.max_documents,
            llm_model=body.llm_model,
            llm_provider=body.llm_provider,
            embedding_model=body.embedding_model,
            embedding_provider=body.embedding_provider,
            embedding_dimension=body.embedding_dimension,
        )
    except WorkspaceServiceError as e:
        if "not found" in str(e).lower():
            raise HTTPException(status_code=404, detail=str(e))
        if "already exists" in str(e):
            raise HTTPException(status_code=409, detail=str(e))
        raise HTTPException(status_code=400, detail=str(e))
    return _workspace_to_response(ws)


@router.get("/tenants/{tenant_id}/workspaces", response_model=WorkspaceListResponse)
async def list_workspaces(
    request: Request,
    tenant_id: UUID,
    offset: int = 0,
    limit: int = 20,
    current_user: CurrentUser = Depends(get_current_user),
) -> WorkspaceListResponse:
    """GET /api/v1/tenants/{tenant_id}/workspaces — 1:1 with Rust list_workspaces."""
    limit = min(100, max(1, limit))
    svc: InMemoryWorkspaceService = request.app.state.workspace_service
    all_ws = await svc.list_workspaces(tenant_id)
    items_slice = all_ws[offset : offset + limit]
    items = [_workspace_to_response(w) for w in items_slice]
    return WorkspaceListResponse(items=items, total=len(items), offset=offset, limit=limit)


@router.get("/tenants/{tenant_id}/workspaces/by-slug/{slug}", response_model=WorkspaceResponse)
async def get_workspace_by_slug(
    request: Request,
    tenant_id: UUID,
    slug: str,
    current_user: CurrentUser = Depends(get_current_user),
) -> WorkspaceResponse:
    """GET /api/v1/tenants/{tenant_id}/workspaces/by-slug/{slug} — 1:1 with Rust get_workspace_by_slug."""
    svc: InMemoryWorkspaceService = request.app.state.workspace_service
    ws = await svc.get_workspace_by_slug(tenant_id, slug)
    if not ws:
        raise HTTPException(status_code=404, detail=f"Workspace with slug '{slug}' not found")
    return _workspace_to_response(ws)


@router.get("/workspaces/{workspace_id}", response_model=WorkspaceResponse)
async def get_workspace(
    request: Request,
    workspace_id: UUID,
    current_user: CurrentUser = Depends(get_current_user),
) -> WorkspaceResponse:
    """GET /api/v1/workspaces/{workspace_id} — 1:1 with Rust get_workspace."""
    svc: InMemoryWorkspaceService = request.app.state.workspace_service
    ws = await svc.get_workspace(workspace_id)
    if not ws:
        raise HTTPException(status_code=404, detail=f"Workspace {workspace_id} not found")
    return _workspace_to_response(ws)


@router.put("/workspaces/{workspace_id}", response_model=WorkspaceResponse)
async def update_workspace(
    request: Request,
    workspace_id: UUID,
    body: UpdateWorkspaceApiRequest,
    current_user: CurrentUser = Depends(get_current_user),
) -> WorkspaceResponse:
    """PUT /api/v1/workspaces/{workspace_id} — 1:1 with Rust update_workspace."""
    svc: InMemoryWorkspaceService = request.app.state.workspace_service
    try:
        ws = await svc.update_workspace(
            workspace_id,
            name=body.name,
            description=body.description,
            is_active=body.is_active,
            max_documents=body.max_documents,
            llm_model=body.llm_model,
            llm_provider=body.llm_provider,
            embedding_model=body.embedding_model,
            embedding_provider=body.embedding_provider,
            embedding_dimension=body.embedding_dimension,
        )
    except WorkspaceServiceError as e:
        raise HTTPException(status_code=404, detail=str(e))
    return _workspace_to_response(ws)


@router.delete("/workspaces/{workspace_id}", status_code=204)
async def delete_workspace(
    request: Request,
    workspace_id: UUID,
    current_user: CurrentUser = Depends(get_current_user),
) -> None:
    """DELETE /api/v1/workspaces/{workspace_id} — 1:1 with Rust delete_workspace (cascade can be stubbed)."""
    svc: InMemoryWorkspaceService = request.app.state.workspace_service
    try:
        await svc.delete_workspace(workspace_id)
    except WorkspaceServiceError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.get("/workspaces/{workspace_id}/stats", response_model=WorkspaceStatsResponse)
async def get_workspace_stats(
    request: Request,
    workspace_id: UUID,
    current_user: CurrentUser = Depends(get_current_user),
) -> WorkspaceStatsResponse:
    """GET /api/v1/workspaces/{workspace_id}/stats — 1:1 with Rust get_workspace_stats (stub zeros for Phase 2)."""
    svc: InMemoryWorkspaceService = request.app.state.workspace_service
    ws = await svc.get_workspace(workspace_id)
    if not ws:
        raise HTTPException(status_code=404, detail=f"Workspace {workspace_id} not found")
    # Phase 2: return zeros; Phase 3+ can integrate orchestrator/graph/vector counts
    return WorkspaceStatsResponse(
        workspace_id=str(workspace_id),
        document_count=0,
        entity_count=0,
        relationship_count=0,
        chunk_count=0,
        embedding_count=0,
        storage_bytes=0,
    )


# --- Parity stubs: workspace metrics, rebuild, reprocess (Rust routes present) ---


@router.get("/workspaces/{workspace_id}/metrics-history")
async def get_metrics_history(
    request: Request,
    workspace_id: UUID,
    current_user: CurrentUser = Depends(get_current_user),
) -> dict:
    """GET /api/v1/workspaces/{workspace_id}/metrics-history — 1:1 stub."""
    svc = getattr(request.app.state, "workspace_service", None)
    if svc:
        ws = await svc.get_workspace(workspace_id)
        if not ws:
            raise HTTPException(status_code=404, detail=f"Workspace {workspace_id} not found")
    return {"metrics": [], "workspace_id": str(workspace_id)}


@router.post("/workspaces/{workspace_id}/metrics-snapshot")
async def trigger_metrics_snapshot(
    request: Request,
    workspace_id: UUID,
    current_user: CurrentUser = Depends(get_current_user),
) -> dict:
    """POST /api/v1/workspaces/{workspace_id}/metrics-snapshot — 1:1 stub."""
    return {"ok": True, "workspace_id": str(workspace_id)}


@router.post("/workspaces/{workspace_id}/rebuild-embeddings")
async def rebuild_embeddings(
    request: Request,
    workspace_id: UUID,
    current_user: CurrentUser = Depends(get_current_user),
) -> dict:
    """POST /api/v1/workspaces/{workspace_id}/rebuild-embeddings — 1:1 stub."""
    return {"accepted": True, "workspace_id": str(workspace_id), "message": "Rebuild queued"}


@router.post("/workspaces/{workspace_id}/rebuild-knowledge-graph")
async def rebuild_knowledge_graph(
    request: Request,
    workspace_id: UUID,
    current_user: CurrentUser = Depends(get_current_user),
) -> dict:
    """POST /api/v1/workspaces/{workspace_id}/rebuild-knowledge-graph — 1:1 stub."""
    return {"accepted": True, "workspace_id": str(workspace_id), "message": "Rebuild queued"}


@router.post("/workspaces/{workspace_id}/reprocess-documents")
async def reprocess_all_documents(
    request: Request,
    workspace_id: UUID,
    current_user: CurrentUser = Depends(get_current_user),
) -> dict:
    """POST /api/v1/workspaces/{workspace_id}/reprocess-documents — 1:1 stub."""
    return {"accepted": True, "workspace_id": str(workspace_id), "message": "Reprocess queued"}
