# In-memory workspace/tenant service (1:1 with Rust InMemoryWorkspaceService)

from __future__ import annotations

import os
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from uuid import UUID, uuid4

# Defaults (match Rust multitenancy.rs)
DEFAULT_LLM_MODEL = "gemma3:12b"
DEFAULT_LLM_PROVIDER = "ollama"
DEFAULT_EMBEDDING_MODEL = "embeddinggemma"
DEFAULT_EMBEDDING_PROVIDER = "ollama"
DEFAULT_EMBEDDING_DIMENSION = 768

PLAN_MAX_WORKSPACES = {"free": 10, "basic": 50, "pro": 500, "enterprise": 1000}


def _default_llm_config() -> tuple[str, str]:
    model = os.environ.get("EDGEQUAKE_DEFAULT_LLM_MODEL", DEFAULT_LLM_MODEL)
    provider = os.environ.get("EDGEQUAKE_DEFAULT_LLM_PROVIDER", DEFAULT_LLM_PROVIDER)
    return (model, provider)


def _default_embedding_config() -> tuple[str, str, int]:
    model = os.environ.get("EDGEQUAKE_DEFAULT_EMBEDDING_MODEL", DEFAULT_EMBEDDING_MODEL)
    provider = os.environ.get(
        "EDGEQUAKE_DEFAULT_EMBEDDING_PROVIDER",
        _detect_provider_from_model(model),
    )
    dim_str = os.environ.get("EDGEQUAKE_DEFAULT_EMBEDDING_DIMENSION")
    dimension = int(dim_str) if dim_str else _detect_dimension_from_model(model)
    return (model, provider, dimension)


def _detect_provider_from_model(model: str) -> str:
    if model.startswith("text-embedding") or model.startswith("ada"):
        return "openai"
    if ":" in model:
        return "ollama"
    if model.startswith("gemma") or model.startswith("llama"):
        return "lmstudio"
    return "openai"


def _detect_dimension_from_model(model: str) -> int:
    if "text-embedding-3-small" in model or "text-embedding-ada-002" in model:
        return 1536
    if "text-embedding-3-large" in model:
        return 3072
    if "embeddinggemma" in model or "nomic-embed-text" in model:
        return 768
    if "mxbai-embed-large" in model:
        return 1024
    if "768" in model:
        return 768
    if "1024" in model:
        return 1024
    if "3072" in model:
        return 3072
    return DEFAULT_EMBEDDING_DIMENSION


def generate_slug(name: str) -> str:
    """URL-friendly slug from name (1:1 with Rust generate_slug)."""
    s = "".join(c if c.isalnum() else "-" for c in name.lower())
    return s.strip("-") or "default"


@dataclass
class TenantRecord:
    """In-memory tenant (1:1 with Rust Tenant)."""

    tenant_id: UUID
    name: str
    slug: str
    description: Optional[str] = None
    plan: str = "free"
    is_active: bool = True
    max_workspaces: int = 10
    default_llm_model: str = ""
    default_llm_provider: str = ""
    default_embedding_model: str = ""
    default_embedding_provider: str = ""
    default_embedding_dimension: int = 768
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))


@dataclass
class WorkspaceRecord:
    """In-memory workspace (1:1 with Rust Workspace)."""

    workspace_id: UUID
    tenant_id: UUID
    name: str
    slug: str
    description: Optional[str] = None
    is_active: bool = True
    max_documents: Optional[int] = None
    llm_model: str = ""
    llm_provider: str = ""
    embedding_model: str = ""
    embedding_provider: str = ""
    embedding_dimension: int = 768
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    def llm_full_id(self) -> str:
        return f"{self.llm_provider}/{self.llm_model}"

    def embedding_full_id(self) -> str:
        return f"{self.embedding_provider}/{self.embedding_model}"


class WorkspaceServiceError(Exception):
    """Workspace service error (validation or internal)."""

    pass


class InMemoryWorkspaceService:
    """In-memory workspace/tenant service (1:1 with Rust InMemoryWorkspaceService)."""

    def __init__(self) -> None:
        self._tenants: Dict[UUID, TenantRecord] = {}
        self._workspaces: Dict[UUID, WorkspaceRecord] = {}
        self._workspaces_by_tenant: Dict[UUID, List[UUID]] = {}

    async def create_tenant(
        self,
        name: str,
        slug: Optional[str] = None,
        description: Optional[str] = None,
        plan: Optional[str] = None,
        default_llm_model: Optional[str] = None,
        default_llm_provider: Optional[str] = None,
        default_embedding_model: Optional[str] = None,
        default_embedding_provider: Optional[str] = None,
        default_embedding_dimension: Optional[int] = None,
    ) -> TenantRecord:
        slug = slug or generate_slug(name)
        for t in self._tenants.values():
            if t.slug == slug:
                raise WorkspaceServiceError(f"Tenant with slug '{slug}' already exists")
        llm_model, llm_provider = _default_llm_config()
        emb_model, emb_provider, emb_dim = _default_embedding_config()
        if default_llm_model is not None:
            llm_model = default_llm_model
        if default_llm_provider is not None:
            llm_provider = default_llm_provider
        if default_embedding_model is not None:
            emb_model = default_embedding_model
        if default_embedding_provider is not None:
            emb_provider = default_embedding_provider
        if default_embedding_dimension is not None:
            emb_dim = default_embedding_dimension
        plan = (plan or "free").lower()
        max_workspaces = PLAN_MAX_WORKSPACES.get(plan, 10)
        now = datetime.now(timezone.utc)
        tenant_id = uuid4()
        tenant = TenantRecord(
            tenant_id=tenant_id,
            name=name,
            slug=slug,
            description=description,
            plan=plan,
            is_active=True,
            max_workspaces=max_workspaces,
            default_llm_model=llm_model,
            default_llm_provider=llm_provider,
            default_embedding_model=emb_model,
            default_embedding_provider=emb_provider,
            default_embedding_dimension=emb_dim,
            created_at=now,
            updated_at=now,
        )
        self._tenants[tenant_id] = tenant
        self._workspaces_by_tenant[tenant_id] = []
        return tenant

    async def list_tenants(self, limit: int = 100, offset: int = 0) -> List[TenantRecord]:
        items = list(self._tenants.values())
        items.sort(key=lambda t: t.created_at, reverse=True)
        return items[offset : offset + limit]

    async def get_tenant(self, tenant_id: UUID) -> Optional[TenantRecord]:
        return self._tenants.get(tenant_id)

    async def update_tenant(
        self,
        tenant_id: UUID,
        name: Optional[str] = None,
        description: Optional[str] = None,
        plan: Optional[str] = None,
        is_active: Optional[bool] = None,
    ) -> TenantRecord:
        t = self._tenants.get(tenant_id)
        if not t:
            raise WorkspaceServiceError(f"Tenant {tenant_id} not found")
        if name is not None:
            t.name = name
        if description is not None:
            t.description = description
        if plan is not None:
            t.plan = plan.lower()
            t.max_workspaces = PLAN_MAX_WORKSPACES.get(t.plan, 10)
        if is_active is not None:
            t.is_active = is_active
        t.updated_at = datetime.now(timezone.utc)
        return t

    async def delete_tenant(self, tenant_id: UUID) -> None:
        if tenant_id not in self._tenants:
            raise WorkspaceServiceError(f"Tenant {tenant_id} not found")
        for wid in list(self._workspaces_by_tenant.get(tenant_id, [])):
            self._workspaces.pop(wid, None)
        self._workspaces_by_tenant.pop(tenant_id, None)
        self._tenants.pop(tenant_id, None)

    async def create_workspace(
        self,
        tenant_id: UUID,
        name: str,
        slug: Optional[str] = None,
        description: Optional[str] = None,
        max_documents: Optional[int] = None,
        llm_model: Optional[str] = None,
        llm_provider: Optional[str] = None,
        embedding_model: Optional[str] = None,
        embedding_provider: Optional[str] = None,
        embedding_dimension: Optional[int] = None,
    ) -> WorkspaceRecord:
        tenant = self._tenants.get(tenant_id)
        if not tenant:
            raise WorkspaceServiceError(f"Tenant {tenant_id} not found")
        slug = slug or generate_slug(name)
        for wid in self._workspaces_by_tenant.get(tenant_id, []):
            w = self._workspaces.get(wid)
            if w and w.slug == slug:
                raise WorkspaceServiceError(
                    f"Workspace with slug '{slug}' already exists in this tenant"
                )
        llm_model = llm_model or tenant.default_llm_model
        llm_provider = llm_provider or tenant.default_llm_provider
        emb_model = embedding_model or tenant.default_embedding_model
        emb_provider = embedding_provider or tenant.default_embedding_provider
        emb_dim = embedding_dimension if embedding_dimension is not None else tenant.default_embedding_dimension
        now = datetime.now(timezone.utc)
        workspace_id = uuid4()
        ws = WorkspaceRecord(
            workspace_id=workspace_id,
            tenant_id=tenant_id,
            name=name,
            slug=slug,
            description=description,
            is_active=True,
            max_documents=max_documents,
            llm_model=llm_model,
            llm_provider=llm_provider,
            embedding_model=emb_model,
            embedding_provider=emb_provider,
            embedding_dimension=emb_dim,
            created_at=now,
            updated_at=now,
        )
        self._workspaces[workspace_id] = ws
        self._workspaces_by_tenant.setdefault(tenant_id, []).append(workspace_id)
        return ws

    async def list_workspaces(self, tenant_id: UUID) -> List[WorkspaceRecord]:
        wids = self._workspaces_by_tenant.get(tenant_id, [])
        return [self._workspaces[w] for w in wids if w in self._workspaces]

    async def get_workspace(self, workspace_id: UUID) -> Optional[WorkspaceRecord]:
        return self._workspaces.get(workspace_id)

    async def get_workspace_by_slug(
        self, tenant_id: UUID, slug: str
    ) -> Optional[WorkspaceRecord]:
        for wid in self._workspaces_by_tenant.get(tenant_id, []):
            w = self._workspaces.get(wid)
            if w and w.slug == slug:
                return w
        return None

    async def update_workspace(
        self,
        workspace_id: UUID,
        name: Optional[str] = None,
        description: Optional[str] = None,
        is_active: Optional[bool] = None,
        max_documents: Optional[int] = None,
        llm_model: Optional[str] = None,
        llm_provider: Optional[str] = None,
        embedding_model: Optional[str] = None,
        embedding_provider: Optional[str] = None,
        embedding_dimension: Optional[int] = None,
    ) -> WorkspaceRecord:
        ws = self._workspaces.get(workspace_id)
        if not ws:
            raise WorkspaceServiceError(f"Workspace {workspace_id} not found")
        if name is not None:
            ws.name = name
        if description is not None:
            ws.description = description
        if is_active is not None:
            ws.is_active = is_active
        if max_documents is not None:
            ws.max_documents = max_documents
        if llm_model is not None:
            ws.llm_model = llm_model
        if llm_provider is not None:
            ws.llm_provider = llm_provider
        if embedding_model is not None:
            ws.embedding_model = embedding_model
        if embedding_provider is not None:
            ws.embedding_provider = embedding_provider
        if embedding_dimension is not None:
            ws.embedding_dimension = embedding_dimension
        ws.updated_at = datetime.now(timezone.utc)
        return ws

    async def delete_workspace(self, workspace_id: UUID) -> None:
        ws = self._workspaces.get(workspace_id)
        if not ws:
            raise WorkspaceServiceError(f"Workspace {workspace_id} not found")
        tenant_id = ws.tenant_id
        self._workspaces.pop(workspace_id, None)
        lst = self._workspaces_by_tenant.get(tenant_id, [])
        if workspace_id in lst:
            lst.remove(workspace_id)
