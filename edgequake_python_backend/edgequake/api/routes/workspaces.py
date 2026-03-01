# Workspaces endpoint (1:1 with Rust — minimal default workspace)

from __future__ import annotations

from typing import Any, Dict, List

from fastapi import APIRouter, Depends, Request

from edgequake.auth import AuthContext, get_optional_auth

router = APIRouter(prefix="/workspaces", tags=["Workspaces"])


@router.get("")
async def list_workspaces(
    request: Request,
    auth: AuthContext = Depends(get_optional_auth),
) -> Dict[str, Any]:
    """List workspaces (1:1 with Rust — return default workspace)."""
    return {
        "workspaces": [
            {
                "id": "default",
                "name": "Default",
                "tenant_id": getattr(auth, "tenant_id", None) or "default",
            }
        ],
    }
