# edgequake.auth.store — KV-backed user and token storage (1:1 with Rust auth key prefixes)

from __future__ import annotations

import json
import secrets
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from uuid import uuid4

# Key prefixes (match Rust)
USER_KEY_PREFIX = "auth:user:"
USER_BY_USERNAME_PREFIX = "auth:user_by_username:"
USER_BY_EMAIL_PREFIX = "auth:user_by_email:"
REFRESH_TOKEN_PREFIX = "auth:refresh_token:"
API_KEY_PREFIX = "auth:api_key:"


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


async def get_user_by_id(kv: Any, user_id: str) -> Optional[Dict[str, Any]]:
    """Get user record by ID (1:1 with Rust get_user_by_id)."""
    key = f"{USER_KEY_PREFIX}{user_id}"
    row = await kv.get_by_id(key)
    if not row:
        return None
    if isinstance(row, dict):
        return row
    if isinstance(row, str):
        return json.loads(row)
    return dict(row)


async def find_user_by_login(kv: Any, login: str) -> Optional[Dict[str, Any]]:
    """Find user by username or email (1:1 with Rust find_user_by_login)."""
    login_lower = login.lower().strip()
    # Try username
    username_key = f"{USER_BY_USERNAME_PREFIX}{login_lower}"
    user_id_val = await kv.get_by_id(username_key)
    if user_id_val is not None:
        uid = user_id_val.get("value", user_id_val) if isinstance(user_id_val, dict) else user_id_val
        if isinstance(uid, str):
            u = await get_user_by_id(kv, uid)
            if u:
                return u
    # Try email
    email_key = f"{USER_BY_EMAIL_PREFIX}{login_lower}"
    user_id_val = await kv.get_by_id(email_key)
    if user_id_val is not None:
        uid = user_id_val.get("value", user_id_val) if isinstance(user_id_val, dict) else user_id_val
        if isinstance(uid, str):
            return await get_user_by_id(kv, uid)
    return None


async def upsert_user(
    kv: Any,
    user_id: str,
    username: str,
    email: str,
    password_hash: str,
    role: str = "user",
) -> None:
    """Store user and username/email indices (1:1 with Rust create_user storage)."""
    now = _now_iso()
    user_record = {
        "user_id": user_id,
        "username": username,
        "email": email,
        "password_hash": password_hash,
        "role": role,
        "is_active": True,
        "created_at": now,
        "updated_at": now,
        "last_login_at": None,
        "metadata": {},
    }
    user_key = f"{USER_KEY_PREFIX}{user_id}"
    username_key = f"{USER_BY_USERNAME_PREFIX}{username.lower()}"
    email_key = f"{USER_BY_EMAIL_PREFIX}{email.lower()}"
    await kv.upsert([
        (user_key, user_record),
        (username_key, {"value": user_id}),
        (email_key, {"value": user_id}),
    ])


async def delete_user(kv: Any, user_id: str, username: str, email: str) -> None:
    """Remove user and indices (1:1 with Rust delete_user)."""
    user_key = f"{USER_KEY_PREFIX}{user_id}"
    username_key = f"{USER_BY_USERNAME_PREFIX}{username.lower()}"
    email_key = f"{USER_BY_EMAIL_PREFIX}{email.lower()}"
    await kv.delete([user_key, username_key, email_key])


async def store_refresh_token(
    kv: Any,
    refresh_token: str,
    user_id: str,
    expires_at_iso: str,
) -> None:
    """Store refresh token record (1:1 with Rust)."""
    key = f"{REFRESH_TOKEN_PREFIX}{refresh_token}"
    record = {
        "token": refresh_token,
        "user_id": user_id,
        "created_at": _now_iso(),
        "expires_at": expires_at_iso,
        "revoked": False,
    }
    await kv.upsert([(key, record)])


async def get_refresh_token(kv: Any, refresh_token: str) -> Optional[Dict[str, Any]]:
    """Get refresh token record."""
    key = f"{REFRESH_TOKEN_PREFIX}{refresh_token}"
    row = await kv.get_by_id(key)
    if not row:
        return None
    return row if isinstance(row, dict) else json.loads(row)


async def revoke_refresh_token(kv: Any, refresh_token: str) -> None:
    """Set revoked=True on refresh token."""
    key = f"{REFRESH_TOKEN_PREFIX}{refresh_token}"
    row = await kv.get_by_id(key)
    if not row:
        return
    record = row if isinstance(row, dict) else json.loads(row)
    record["revoked"] = True
    await kv.upsert([(key, record)])


def generate_api_key_raw() -> str:
    """Generate 32-char alphanumeric key (1:1 with Rust generate_api_key)."""
    return "".join(secrets.choice("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789") for _ in range(32))


async def store_api_key(
    kv: Any,
    key_id: str,
    user_id: str,
    key_hash: str,
    prefix: str,
    name: Optional[str] = None,
    scopes: Optional[List[str]] = None,
    expires_at_iso: Optional[str] = None,
) -> None:
    """Store API key record."""
    key = f"{API_KEY_PREFIX}{key_id}"
    record = {
        "key_id": key_id,
        "user_id": user_id,
        "key_hash": key_hash,
        "prefix": prefix,
        "name": name,
        "scopes": scopes or ["read", "write"],
        "is_active": True,
        "created_at": _now_iso(),
        "expires_at": expires_at_iso,
        "last_used_at": None,
    }
    await kv.upsert([(key, record)])


async def get_api_key(kv: Any, key_id: str) -> Optional[Dict[str, Any]]:
    """Get API key record by key_id."""
    key = f"{API_KEY_PREFIX}{key_id}"
    row = await kv.get_by_id(key)
    if not row:
        return None
    return row if isinstance(row, dict) else json.loads(row)


async def revoke_api_key(kv: Any, key_id: str) -> None:
    """Set is_active=False on API key."""
    key = f"{API_KEY_PREFIX}{key_id}"
    row = await kv.get_by_id(key)
    if not row:
        return
    record = row if isinstance(row, dict) else json.loads(row)
    record["is_active"] = False
    await kv.upsert([(key, record)])


async def list_api_keys_for_user(kv: Any, user_id: str) -> List[Dict[str, Any]]:
    """List API keys for user (scan by prefix; KV may not support prefix, return [] if not)."""
    # Rust uses prefix scan; our memory KV has keys() - filter by prefix and user_id
    try:
        all_keys = await kv.keys()
    except Exception:
        return []
    prefix = API_KEY_PREFIX
    out = []
    for k in all_keys:
        if not k.startswith(prefix):
            continue
        row = await kv.get_by_id(k)
        if row and isinstance(row, dict) and row.get("user_id") == user_id:
            out.append(row)
    return out
