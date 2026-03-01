# User management endpoints (1:1 with Rust handlers/auth: create_user, list_users, get_user, delete_user)

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel

from edgequake.auth.dependency import CurrentUser, get_current_user
from edgequake.auth.store import delete_user, get_user_by_id, upsert_user

router = APIRouter(prefix="/users", tags=["User Management"])

USER_KEY_PREFIX = "auth:user:"


class CreateUserRequest(BaseModel):
    username: str
    email: str
    password: str
    role: Optional[str] = None


class UserInfo(BaseModel):
    user_id: str
    username: str
    email: str
    role: str


class CreateUserResponse(BaseModel):
    user: UserInfo
    created_at: str


class ListUsersQuery(BaseModel):
    page: int = 1
    page_size: int = 20
    role: Optional[str] = None


class ListUsersResponse(BaseModel):
    users: list[UserInfo]
    total: int
    page: int
    page_size: int
    total_pages: int


def _user_record_to_info(rec: dict) -> UserInfo:
    return UserInfo(
        user_id=rec["user_id"],
        username=rec.get("username", ""),
        email=rec.get("email", ""),
        role=rec.get("role", "user"),
    )


@router.post("", response_model=CreateUserResponse, status_code=201)
async def create_user(
    request: Request,
    body: CreateUserRequest,
    current_user: CurrentUser = Depends(get_current_user),
) -> CreateUserResponse:
    """POST /api/v1/users — 1:1 with Rust create_user."""
    if not body.username.strip():
        raise HTTPException(status_code=400, detail="Username is required")
    if not body.email.strip():
        raise HTTPException(status_code=400, detail="Email is required")
    if not body.password:
        raise HTTPException(status_code=400, detail="Password is required")

    kv = request.app.state.kv_storage
    password_service = request.app.state.password_service

    from edgequake.auth.store import find_user_by_login
    existing = await find_user_by_login(kv, body.username)
    if existing:
        raise HTTPException(status_code=409, detail="Username already exists")
    existing = await find_user_by_login(kv, body.email)
    if existing:
        raise HTTPException(status_code=409, detail="Email already exists")

    try:
        password_hash = password_service.hash_password(body.password)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    role = (body.role or "user").lower()
    if role not in ("admin", "user", "readonly"):
        role = "user"
    user_id = str(__import__("uuid").uuid4())
    created_at = __import__("datetime").datetime.now(__import__("datetime").timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    await upsert_user(kv, user_id, body.username.strip(), body.email.strip(), password_hash, role)

    return CreateUserResponse(
        user=UserInfo(user_id=user_id, username=body.username.strip(), email=body.email.strip(), role=role),
        created_at=created_at,
    )


@router.get("", response_model=ListUsersResponse)
async def list_users(
    request: Request,
    page: int = 1,
    page_size: int = 20,
    role: Optional[str] = None,
    current_user: CurrentUser = Depends(get_current_user),
) -> ListUsersResponse:
    """GET /api/v1/users — 1:1 with Rust list_users (paginated)."""
    page = max(1, page)
    page_size = min(100, max(1, page_size))
    kv = request.app.state.kv_storage
    keys = await kv.keys()
    user_keys = [k for k in keys if k.startswith(USER_KEY_PREFIX)]
    users: list[UserInfo] = []
    for k in user_keys:
        rec = await get_user_by_id(kv, k[len(USER_KEY_PREFIX):])
        if rec and (role is None or rec.get("role") == role):
            users.append(_user_record_to_info(rec))
    total = len(users)
    start = (page - 1) * page_size
    page_users = users[start : start + page_size]
    total_pages = (total + page_size - 1) // page_size if total else 0
    return ListUsersResponse(users=page_users, total=total, page=page, page_size=page_size, total_pages=total_pages)


@router.get("/{user_id}", response_model=UserInfo)
async def get_user(
    request: Request,
    user_id: str,
    current_user: CurrentUser = Depends(get_current_user),
) -> UserInfo:
    """GET /api/v1/users/{user_id} — 1:1 with Rust get_user."""
    kv = request.app.state.kv_storage
    rec = await get_user_by_id(kv, user_id)
    if not rec:
        raise HTTPException(status_code=404, detail=f"User not found: {user_id}")
    return _user_record_to_info(rec)


@router.delete("/{user_id}", status_code=204)
async def delete_user_route(
    request: Request,
    user_id: str,
    current_user: CurrentUser = Depends(get_current_user),
) -> None:
    """DELETE /api/v1/users/{user_id} — 1:1 with Rust delete_user."""
    kv = request.app.state.kv_storage
    rec = await get_user_by_id(kv, user_id)
    if not rec:
        raise HTTPException(status_code=404, detail=f"User not found: {user_id}")
    await delete_user(kv, user_id, rec.get("username", ""), rec.get("email", ""))
    return None
