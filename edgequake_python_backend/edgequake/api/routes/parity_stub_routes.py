# Parity stubs: routes present in Rust but not yet fully implemented in Python (1:1 path/method parity)

from __future__ import annotations

from typing import Any, Dict

from fastapi import APIRouter, Depends, Request

from edgequake.auth import AuthContext, get_optional_auth

# --- Conversations (Rust: conversations.rs) ---
conversations_router = APIRouter(prefix="/conversations", tags=["Conversations"])


@conversations_router.get("")
async def list_conversations(request: Request, auth: AuthContext = Depends(get_optional_auth)) -> Dict[str, Any]:
    return {"conversations": [], "total": 0}


@conversations_router.post("")
async def create_conversation(request: Request, auth: AuthContext = Depends(get_optional_auth)) -> Dict[str, Any]:
    return {"id": "", "title": None, "created_at": "", "updated_at": ""}


@conversations_router.post("/import")
async def import_conversations(request: Request, auth: AuthContext = Depends(get_optional_auth)) -> Dict[str, Any]:
    return {"imported": 0, "failed": 0}


@conversations_router.post("/bulk/delete")
async def bulk_delete_conversations(request: Request, auth: AuthContext = Depends(get_optional_auth)) -> Dict[str, Any]:
    return {"deleted": 0}


@conversations_router.post("/bulk/archive")
async def bulk_archive_conversations(request: Request, auth: AuthContext = Depends(get_optional_auth)) -> Dict[str, Any]:
    return {"archived": 0}


@conversations_router.post("/bulk/move")
async def bulk_move_conversations(request: Request, auth: AuthContext = Depends(get_optional_auth)) -> Dict[str, Any]:
    return {"moved": 0}


@conversations_router.get("/{id}")
async def get_conversation(request: Request, id: str, auth: AuthContext = Depends(get_optional_auth)) -> Dict[str, Any]:
    return {"id": id, "title": None, "created_at": "", "updated_at": ""}


@conversations_router.patch("/{id}")
async def update_conversation(request: Request, id: str, auth: AuthContext = Depends(get_optional_auth)) -> Dict[str, Any]:
    return {"id": id, "title": None, "created_at": "", "updated_at": ""}


@conversations_router.delete("/{id}", status_code=204)
async def delete_conversation(request: Request, id: str, auth: AuthContext = Depends(get_optional_auth)) -> None:
    pass


@conversations_router.get("/{id}/messages")
async def list_messages(request: Request, id: str, auth: AuthContext = Depends(get_optional_auth)) -> Dict[str, Any]:
    return {"messages": []}


@conversations_router.post("/{id}/messages")
async def create_message(request: Request, id: str, auth: AuthContext = Depends(get_optional_auth)) -> Dict[str, Any]:
    return {"id": "", "role": "user", "content": "", "created_at": ""}


@conversations_router.post("/{id}/share")
async def share_conversation(request: Request, id: str, auth: AuthContext = Depends(get_optional_auth)) -> Dict[str, Any]:
    return {"share_id": "", "url": ""}


@conversations_router.delete("/{id}/share", status_code=204)
async def unshare_conversation(request: Request, id: str, auth: AuthContext = Depends(get_optional_auth)) -> None:
    pass


# --- Messages (Rust: PATCH/DELETE /messages/{message_id}) ---
messages_router = APIRouter(prefix="/messages", tags=["Messages"])


@messages_router.patch("/{message_id}")
async def update_message(request: Request, message_id: str, auth: AuthContext = Depends(get_optional_auth)) -> Dict[str, Any]:
    return {"id": message_id, "role": "user", "content": "", "created_at": ""}


@messages_router.delete("/{message_id}", status_code=204)
async def delete_message(request: Request, message_id: str, auth: AuthContext = Depends(get_optional_auth)) -> None:
    pass


# --- Folders ---
folders_router = APIRouter(prefix="/folders", tags=["Folders"])


@folders_router.get("")
async def list_folders(request: Request, auth: AuthContext = Depends(get_optional_auth)) -> Dict[str, Any]:
    return {"folders": []}


@folders_router.post("")
async def create_folder(request: Request, auth: AuthContext = Depends(get_optional_auth)) -> Dict[str, Any]:
    return {"id": "", "name": "", "parent_id": None}


@folders_router.patch("/{folder_id}")
async def update_folder(request: Request, folder_id: str, auth: AuthContext = Depends(get_optional_auth)) -> Dict[str, Any]:
    return {"id": folder_id, "name": "", "parent_id": None}


@folders_router.delete("/{folder_id}", status_code=204)
async def delete_folder(request: Request, folder_id: str, auth: AuthContext = Depends(get_optional_auth)) -> None:
    pass


# --- Shared (public access) ---
shared_router = APIRouter(prefix="/shared", tags=["Shared"])


@shared_router.get("/{share_id}")
async def get_shared_conversation(request: Request, share_id: str) -> Dict[str, Any]:
    return {"id": "", "title": None, "messages": []}


# --- Pipeline (Rust: pipeline.rs) ---
pipeline_router = APIRouter(prefix="/pipeline", tags=["Pipeline"])


@pipeline_router.get("/status")
async def get_pipeline_status(request: Request, auth: AuthContext = Depends(get_optional_auth)) -> Dict[str, Any]:
    return {
        "is_busy": False,
        "job_name": None,
        "job_start": None,
        "total_documents": 0,
        "processed_documents": 0,
        "current_batch": 0,
        "total_batches": 0,
        "latest_message": None,
        "history_messages": [],
    }


@pipeline_router.post("/cancel")
async def cancel_pipeline(request: Request, auth: AuthContext = Depends(get_optional_auth)) -> Dict[str, Any]:
    return {"cancelled": True, "message": "Pipeline cancelled"}


@pipeline_router.get("/queue-metrics")
async def get_queue_metrics(request: Request, auth: AuthContext = Depends(get_optional_auth)) -> Dict[str, Any]:
    return {"pending": 0, "running": 0, "completed": 0, "failed": 0}


@pipeline_router.get("/costs/pricing")
async def get_model_pricing(request: Request, auth: AuthContext = Depends(get_optional_auth)) -> Dict[str, Any]:
    return {"providers": []}


@pipeline_router.post("/costs/estimate")
async def estimate_cost(request: Request, auth: AuthContext = Depends(get_optional_auth)) -> Dict[str, Any]:
    return {"estimated_cost": 0, "currency": "USD"}


# --- Costs (Rust: costs.rs) ---
costs_router = APIRouter(prefix="/costs", tags=["Costs"])


@costs_router.get("/summary")
async def get_cost_summary(request: Request, auth: AuthContext = Depends(get_optional_auth)) -> Dict[str, Any]:
    return {"total_spent": 0, "period": "month", "currency": "USD"}


@costs_router.get("/history")
async def get_cost_history(request: Request, auth: AuthContext = Depends(get_optional_auth)) -> Dict[str, Any]:
    return {"entries": []}


@costs_router.get("/budget")
async def get_budget_status(request: Request, auth: AuthContext = Depends(get_optional_auth)) -> Dict[str, Any]:
    return {"limit": 0, "spent": 0, "remaining": 0}


@costs_router.patch("/budget")
async def update_budget(request: Request, auth: AuthContext = Depends(get_optional_auth)) -> Dict[str, Any]:
    return {"limit": 0, "spent": 0, "remaining": 0}


# --- Chunks (Rust: lineage.rs get_chunk_detail) ---
chunks_router = APIRouter(prefix="/chunks", tags=["Chunks"])


@chunks_router.get("/{chunk_id}")
async def get_chunk_detail(request: Request, chunk_id: str, auth: AuthContext = Depends(get_optional_auth)) -> Dict[str, Any]:
    return {
        "chunk_id": chunk_id,
        "document_id": None,
        "content": "",
        "index": 0,
        "metadata": {},
    }


# --- Entity provenance (Rust: entities get_entity_provenance) ---
provenance_router = APIRouter(prefix="/entities", tags=["Entity Provenance"])


@provenance_router.get("/{entity_id}/provenance")
async def get_entity_provenance(request: Request, entity_id: str, auth: AuthContext = Depends(get_optional_auth)) -> Dict[str, Any]:
    return {"entity_id": entity_id, "sources": [], "chunks": []}


# --- Settings (Rust: settings.rs) ---
settings_router = APIRouter(prefix="/settings", tags=["Settings"])


@settings_router.get("/provider/status")
async def get_provider_status(request: Request, auth: AuthContext = Depends(get_optional_auth)) -> Dict[str, Any]:
    return {"providers": [], "default_llm": None, "default_embedding": None}


@settings_router.get("/providers")
async def list_available_providers(request: Request, auth: AuthContext = Depends(get_optional_auth)) -> Dict[str, Any]:
    return {"providers": []}
