# Tenant endpoints (1:1 with Rust handlers/workspaces: create, list, get, update, delete)

from __future__ import annotations

from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel

from edgequake.auth.dependency import CurrentUser, get_current_user
from edgequake.workspaces import InMemoryWorkspaceService, TenantRecord
from edgequake.workspaces.memory_service import WorkspaceServiceError

router = APIRouter(prefix="/tenants", tags=["Tenants"])


# --- Request/Response DTOs (match Rust workspaces_types.rs) ---

class CreateTenantRequest(BaseModel):
    name: str
    slug: Optional[str] = None
    description: Optional[str] = None
    plan: Optional[str] = None
    default_llm_model: Optional[str] = None
    default_llm_provider: Optional[str] = None
    default_embedding_model: Optional[str] = None
    default_embedding_provider: Optional[str] = None
    default_embedding_dimension: Optional[int] = None


class UpdateTenantRequest(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    plan: Optional[str] = None
    is_active: Optional[bool] = None


class TenantResponse(BaseModel):
    id: str
    name: str
    slug: str
    plan: str
    is_active: bool
    max_workspaces: int
    default_llm_model: str
    default_llm_provider: str
    default_llm_full_id: str
    default_embedding_model: str
    default_embedding_provider: str
    default_embedding_dimension: int
    default_embedding_full_id: str
    created_at: str
    updated_at: str


class TenantListResponse(BaseModel):
    items: list[TenantResponse]
    total: int
    offset: int
    limit: int


def _tenant_to_response(t: TenantRecord) -> TenantResponse:
    return TenantResponse(
        id=str(t.tenant_id),
        name=t.name,
        slug=t.slug,
        plan=t.plan,
        is_active=t.is_active,
        max_workspaces=t.max_workspaces,
        default_llm_model=t.default_llm_model,
        default_llm_provider=t.default_llm_provider,
        default_llm_full_id=f"{t.default_llm_provider}/{t.default_llm_model}",
        default_embedding_model=t.default_embedding_model,
        default_embedding_provider=t.default_embedding_provider,
        default_embedding_dimension=t.default_embedding_dimension,
        default_embedding_full_id=f"{t.default_embedding_provider}/{t.default_embedding_model}",
        created_at=t.created_at.strftime("%Y-%m-%dT%H:%M:%SZ"),
        updated_at=t.updated_at.strftime("%Y-%m-%dT%H:%M:%SZ"),
    )


@router.post("", response_model=TenantResponse, status_code=201)
async def create_tenant(
    request: Request,
    body: CreateTenantRequest,
    current_user: CurrentUser = Depends(get_current_user),
) -> TenantResponse:
    """POST /api/v1/tenants — 1:1 with Rust create_tenant."""
    svc: InMemoryWorkspaceService = request.app.state.workspace_service
    try:
        tenant = await svc.create_tenant(
            name=body.name,
            slug=body.slug,
            description=body.description,
            plan=body.plan,
            default_llm_model=body.default_llm_model,
            default_llm_provider=body.default_llm_provider,
            default_embedding_model=body.default_embedding_model,
            default_embedding_provider=body.default_embedding_provider,
            default_embedding_dimension=body.default_embedding_dimension,
        )
    except WorkspaceServiceError as e:
        if "already exists" in str(e):
            raise HTTPException(status_code=409, detail=str(e))
        raise HTTPException(status_code=400, detail=str(e))
    return _tenant_to_response(tenant)


@router.get("", response_model=TenantListResponse)
async def list_tenants(
    request: Request,
    offset: int = 0,
    limit: int = 20,
    current_user: CurrentUser = Depends(get_current_user),
) -> TenantListResponse:
    """GET /api/v1/tenants — 1:1 with Rust list_tenants."""
    limit = min(100, max(1, limit))
    svc: InMemoryWorkspaceService = request.app.state.workspace_service
    tenants = await svc.list_tenants(limit=limit, offset=offset)
    items = [_tenant_to_response(t) for t in tenants]
    return TenantListResponse(items=items, total=len(items), offset=offset, limit=limit)


@router.get("/{tenant_id}", response_model=TenantResponse)
async def get_tenant(
    request: Request,
    tenant_id: UUID,
    current_user: CurrentUser = Depends(get_current_user),
) -> TenantResponse:
    """GET /api/v1/tenants/{tenant_id} — 1:1 with Rust get_tenant."""
    svc: InMemoryWorkspaceService = request.app.state.workspace_service
    tenant = await svc.get_tenant(tenant_id)
    if not tenant:
        raise HTTPException(status_code=404, detail=f"Tenant {tenant_id} not found")
    return _tenant_to_response(tenant)


@router.put("/{tenant_id}", response_model=TenantResponse)
async def update_tenant(
    request: Request,
    tenant_id: UUID,
    body: UpdateTenantRequest,
    current_user: CurrentUser = Depends(get_current_user),
) -> TenantResponse:
    """PUT /api/v1/tenants/{tenant_id} — 1:1 with Rust update_tenant."""
    svc: InMemoryWorkspaceService = request.app.state.workspace_service
    try:
        tenant = await svc.update_tenant(
            tenant_id,
            name=body.name,
            description=body.description,
            plan=body.plan,
            is_active=body.is_active,
        )
    except WorkspaceServiceError as e:
        raise HTTPException(status_code=404, detail=str(e))
    return _tenant_to_response(tenant)


@router.delete("/{tenant_id}", status_code=204)
async def delete_tenant(
    request: Request,
    tenant_id: UUID,
    current_user: CurrentUser = Depends(get_current_user),
) -> None:
    """DELETE /api/v1/tenants/{tenant_id} — 1:1 with Rust delete_tenant."""
    svc: InMemoryWorkspaceService = request.app.state.workspace_service
    try:
        await svc.delete_tenant(tenant_id)
    except WorkspaceServiceError as e:
        raise HTTPException(status_code=404, detail=str(e))
