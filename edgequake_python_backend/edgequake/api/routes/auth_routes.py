# Auth endpoints (1:1 with Rust handlers/auth: login, refresh, logout, get_me)

from __future__ import annotations

from datetime import datetime, timezone, timedelta
from typing import Optional

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel

from edgequake.auth import JwtService, PasswordService
from edgequake.auth.error import AuthError
from edgequake.auth.dependency import CurrentUser, get_current_user
from edgequake.auth.store import (
    find_user_by_login,
    get_refresh_token,
    get_user_by_id,
    revoke_refresh_token,
    store_refresh_token,
)
from uuid import UUID, uuid4

router = APIRouter(prefix="/auth", tags=["Authentication"])


# ---------- Request/Response schemas (1:1 with Rust auth_types) ----------

class LoginRequest(BaseModel):
    username: str
    password: str


class UserInfo(BaseModel):
    user_id: str
    username: str
    email: str
    role: str


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "Bearer"
    expires_in: int
    refresh_token: str
    user: UserInfo


class RefreshTokenRequest(BaseModel):
    refresh_token: str


class RefreshTokenResponse(BaseModel):
    access_token: str
    token_type: str = "Bearer"
    expires_in: int


class GetMeResponse(BaseModel):
    user: UserInfo


# ---------- Handlers ----------

@router.post("/login", response_model=LoginResponse)
async def login(
    request: Request,
    body: LoginRequest,
) -> LoginResponse:
    """POST /api/v1/auth/login — 1:1 with Rust login."""
    kv = request.app.state.kv_storage
    jwt_service: JwtService = request.app.state.jwt_service
    password_service: PasswordService = request.app.state.password_service

    user = await find_user_by_login(kv, body.username)
    if not user:
        raise AuthError.invalid_credentials()
    if not user.get("is_active", True):
        raise AuthError.account_inactive()

    if not password_service.verify_password(body.password, user["password_hash"]):
        raise AuthError.invalid_credentials()

    user_id = user["user_id"]
    role = user.get("role", "user")
    try:
        uid = UUID(user_id)
    except (ValueError, TypeError):
        uid = uuid4()
    access_token = jwt_service.generate_token(uid, role)

    refresh_token = str(uuid4())
    expires_at = datetime.now(timezone.utc) + timedelta(days=30)
    await store_refresh_token(kv, refresh_token, user_id, expires_at.strftime("%Y-%m-%dT%H:%M:%SZ"))

    return LoginResponse(
        access_token=access_token,
        token_type="Bearer",
        expires_in=jwt_service.expiry_seconds(),
        refresh_token=refresh_token,
        user=UserInfo(
            user_id=user_id,
            username=user.get("username", ""),
            email=user.get("email", ""),
            role=role,
        ),
    )


@router.post("/refresh", response_model=RefreshTokenResponse)
async def refresh_token(
    request: Request,
    body: RefreshTokenRequest,
) -> RefreshTokenResponse:
    """POST /api/v1/auth/refresh — 1:1 with Rust refresh_token."""
    kv = request.app.state.kv_storage
    jwt_service: JwtService = request.app.state.jwt_service

    record = await get_refresh_token(kv, body.refresh_token)
    if not record:
        raise AuthError.invalid_token("Invalid or expired refresh token")
    if record.get("revoked"):
        raise AuthError.invalid_token("Invalid or expired refresh token")
    exp_str = record.get("expires_at") or ""
    try:
        exp_dt = datetime.fromisoformat(exp_str.replace("Z", "+00:00"))
        if exp_dt < datetime.now(timezone.utc):
            raise AuthError.token_expired()
    except Exception:
        raise AuthError.invalid_token("Invalid or expired refresh token")

    user = await get_user_by_id(kv, record["user_id"])
    if not user:
        raise AuthError.user_not_found()

    try:
        uid = UUID(user["user_id"])
    except (ValueError, TypeError):
        uid = uuid4()
    access_token = jwt_service.generate_token(uid, user.get("role", "user"))
    return RefreshTokenResponse(
        access_token=access_token,
        token_type="Bearer",
        expires_in=jwt_service.expiry_seconds(),
    )


@router.post("/logout", status_code=204)
async def logout(
    request: Request,
    body: RefreshTokenRequest,
) -> None:
    """POST /api/v1/auth/logout — 1:1 with Rust logout (revoke refresh token)."""
    kv = request.app.state.kv_storage
    await revoke_refresh_token(kv, body.refresh_token)
    return None


@router.get("/me", response_model=GetMeResponse)
async def get_me(
    request: Request,
    current_user: CurrentUser = Depends(get_current_user),
) -> GetMeResponse:
    """GET /api/v1/auth/me — 1:1 with Rust get_me."""
    return GetMeResponse(
        user=UserInfo(
            user_id=current_user.user_id,
            username=current_user.username,
            email=current_user.email,
            role=current_user.role,
        ),
    )
