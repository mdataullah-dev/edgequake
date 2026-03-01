# API key endpoints (1:1 with Rust handlers/auth: create_api_key, list_api_keys, revoke_api_key)

from __future__ import annotations

from datetime import datetime, timezone, timedelta
from typing import Optional
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel

from edgequake.auth.dependency import CurrentUser, get_current_user
from edgequake.auth.store import (
    generate_api_key_raw,
    get_api_key,
    list_api_keys_for_user,
    revoke_api_key,
    store_api_key,
)

router = APIRouter(prefix="/api-keys", tags=["API Keys"])


class CreateApiKeyRequest(BaseModel):
    name: Optional[str] = None
    scopes: Optional[list[str]] = None
    expires_in_days: Optional[int] = None


class CreateApiKeyResponse(BaseModel):
    key_id: str
    api_key: str
    prefix: str
    scopes: list[str]
    expires_at: Optional[str] = None
    created_at: str


class ApiKeySummary(BaseModel):
    key_id: str
    prefix: str
    name: Optional[str] = None
    scopes: list[str]
    is_active: bool
    last_used_at: Optional[str] = None
    expires_at: Optional[str] = None
    created_at: str


class ListApiKeysQuery(BaseModel):
    page: int = 1
    page_size: int = 20


class ListApiKeysResponse(BaseModel):
    keys: list[ApiKeySummary]
    total: int
    page: int
    page_size: int
    total_pages: int


class RevokeApiKeyResponse(BaseModel):
    key_id: str
    message: str


@router.post("", response_model=CreateApiKeyResponse, status_code=201)
async def create_api_key(
    request: Request,
    body: CreateApiKeyRequest,
    current_user: CurrentUser = Depends(get_current_user),
) -> CreateApiKeyResponse:
    """POST /api/v1/api-keys — 1:1 with Rust create_api_key."""
    kv = request.app.state.kv_storage
    password_service = request.app.state.password_service

    key_id = str(uuid4())
    raw = generate_api_key_raw()
    prefix = f"eq_{raw[:8]}"
    full_key = prefix + raw[8:]
    key_hash = password_service.hash_password(full_key)

    now = datetime.now(timezone.utc)
    expires_at = None
    if body.expires_in_days is not None:
        expires_at = (now + timedelta(days=body.expires_in_days)).strftime("%Y-%m-%dT%H:%M:%SZ")
    created_at = now.strftime("%Y-%m-%dT%H:%M:%SZ")
    scopes = body.scopes or ["read", "write"]

    await store_api_key(
        kv, key_id, current_user.user_id, key_hash, prefix,
        name=body.name, scopes=scopes, expires_at_iso=expires_at,
    )
    return CreateApiKeyResponse(
        key_id=key_id,
        api_key=full_key,
        prefix=prefix,
        scopes=scopes,
        expires_at=expires_at,
        created_at=created_at,
    )


@router.get("", response_model=ListApiKeysResponse)
async def list_api_keys(
    request: Request,
    page: int = 1,
    page_size: int = 20,
    current_user: CurrentUser = Depends(get_current_user),
) -> ListApiKeysResponse:
    """GET /api/v1/api-keys — 1:1 with Rust list_api_keys."""
    page = max(1, page)
    page_size = min(100, max(1, page_size))
    kv = request.app.state.kv_storage
    all_keys = await list_api_keys_for_user(kv, current_user.user_id)
    total = len(all_keys)
    start = (page - 1) * page_size
    page_items = all_keys[start : start + page_size]
    keys = [
        ApiKeySummary(
            key_id=r["key_id"],
            prefix=r["prefix"],
            name=r.get("name"),
            scopes=r.get("scopes") or [],
            is_active=r.get("is_active", True),
            last_used_at=r.get("last_used_at"),
            expires_at=r.get("expires_at"),
            created_at=r.get("created_at", ""),
        )
        for r in page_items
    ]
    total_pages = (total + page_size - 1) // page_size if total else 0
    return ListApiKeysResponse(keys=keys, total=total, page=page, page_size=page_size, total_pages=total_pages)


@router.delete("/{key_id}", response_model=RevokeApiKeyResponse)
async def revoke_api_key_route(
    request: Request,
    key_id: str,
    current_user: CurrentUser = Depends(get_current_user),
) -> RevokeApiKeyResponse:
    """DELETE /api/v1/api-keys/{key_id} — 1:1 with Rust revoke_api_key."""
    kv = request.app.state.kv_storage
    rec = await get_api_key(kv, key_id)
    if not rec:
        raise HTTPException(status_code=404, detail=f"API key not found: {key_id}")
    if rec.get("user_id") != current_user.user_id:
        raise HTTPException(status_code=404, detail=f"API key not found: {key_id}")
    await revoke_api_key(kv, key_id)
    return RevokeApiKeyResponse(key_id=key_id, message="API key has been revoked")
