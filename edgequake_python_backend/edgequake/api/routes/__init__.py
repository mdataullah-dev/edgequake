# edgequake.api.routes — API route modules

from .health import router as health_router
from .documents import router as documents_router
from .query import router as query_router
from .graph import router as graph_router
from .pdf import router as pdf_router
from .models import router as models_router
from .workspaces_routes import router as workspaces_router
from .tasks import router as tasks_router
from .auth_routes import router as auth_router
from .users_routes import router as users_router
from .api_keys_routes import router as api_keys_router
from .tenants_routes import router as tenants_router
from .lineage_routes import router as lineage_router
from .websocket_routes import router as websocket_router
from .metrics_routes import router as metrics_router
from .ollama_routes import router as ollama_router
from .chat_routes import router as chat_router
from .parity_stub_routes import (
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

__all__ = [
    "health_router",
    "documents_router",
    "query_router",
    "graph_router",
    "pdf_router",
    "models_router",
    "workspaces_router",
    "tasks_router",
    "auth_router",
    "users_router",
    "api_keys_router",
    "tenants_router",
    "lineage_router",
    "websocket_router",
    "metrics_router",
    "ollama_router",
    "chat_router",
    "conversations_router",
    "messages_router",
    "folders_router",
    "shared_router",
    "pipeline_router",
    "costs_router",
    "chunks_router",
    "provenance_router",
    "settings_router",
]
