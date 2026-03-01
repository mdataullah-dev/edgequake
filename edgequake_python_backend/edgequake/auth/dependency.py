# edgequake.auth.dependency — FastAPI auth dependency (1:1 with Rust auth middleware)

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from fastapi import Depends, Header, Request

from .error import AuthError
from .jwt_service import JwtClaims
from .rbac import Permission, RbacService
from .store import get_user_by_id
from .types import Role


@dataclass
class AuthContext:
    """Authenticated user/tenant context (1:1 with Rust TenantContext)."""

    user_id: Optional[str] = None
    tenant_id: Optional[str] = None
    workspace_id: Optional[str] = None
    api_key_id: Optional[str] = None


@dataclass
class CurrentUser:
    """Authenticated user from JWT (1:1 with Rust UserInfo for get_me)."""

    user_id: str
    username: str
    email: str
    role: str


@dataclass
class AuthUser:
    """Authenticated user with claims and RBAC (1:1 with Rust extractors AuthUser)."""

    user_id: str
    role: Role
    claims: JwtClaims

    def is_admin(self) -> bool:
        return self.role == Role.ADMIN

    def tenant_id(self) -> Optional[str]:
        return self.claims.tenant_id

    def workspace_id(self) -> Optional[str]:
        return self.claims.workspace_id

    def has_permission(self, rbac: RbacService, permission: Permission) -> bool:
        return rbac.has_permission(self.role, permission)

    def require_permission(self, rbac: RbacService, permission: Permission) -> None:
        rbac.require_permission(self.role, permission)


def _bearer_token(authorization: Optional[str]) -> Optional[str]:
    """Extract token from Authorization header; require exact 'Bearer <token>' (1:1 with Rust)."""
    if not authorization or not authorization.startswith("Bearer "):
        return None
    token = authorization[7:].strip()
    if not token:
        return None
    return token


async def get_optional_auth(
    request: Request,
    authorization: Optional[str] = Header(None),
    x_tenant_id: Optional[str] = Header(None, alias="X-Tenant-ID"),
    x_workspace_id: Optional[str] = Header(None, alias="X-Workspace-ID"),
) -> AuthContext:
    """Extract auth context; when Bearer JWT present, verify and fill from claims (1:1 optional auth)."""
    tenant_id = x_tenant_id or "default"
    workspace_id = x_workspace_id or "default"
    user_id = None
    api_key_id = None

    token = _bearer_token(authorization)
    if not token:
        return AuthContext(tenant_id=tenant_id, workspace_id=workspace_id)

    # API key heuristic: eqk_ or sk_ prefix — don't verify in optional auth
    if token.startswith("eqk_") or token.startswith("sk_"):
        api_key_id = token[: min(24, len(token))]
        return AuthContext(
            tenant_id=tenant_id,
            workspace_id=workspace_id,
            api_key_id=api_key_id,
        )

    # JWT: verify and populate from claims
    jwt_service = getattr(request.app.state, "jwt_service", None)
    if not jwt_service:
        return AuthContext(tenant_id=tenant_id, workspace_id=workspace_id)
    try:
        claims = jwt_service.verify_token(token)
        user_id = claims.sub
        if claims.tenant_id is not None:
            tenant_id = claims.tenant_id
        if claims.workspace_id is not None:
            workspace_id = claims.workspace_id
    except AuthError:
        pass  # optional auth: invalid/expired token => unauthenticated context
    return AuthContext(
        user_id=user_id,
        tenant_id=tenant_id,
        workspace_id=workspace_id,
        api_key_id=api_key_id,
    )


async def get_current_user(request: Request) -> CurrentUser:
    """Verify Bearer JWT and return current user (1:1 with Rust get_me auth). Raises AuthError."""
    authorization = request.headers.get("Authorization")
    if not authorization:
        raise AuthError.missing_token()
    if not authorization.startswith("Bearer "):
        raise AuthError.invalid_authorization_header("Expected 'Bearer <token>'")
    token = authorization[7:].strip()
    if not token:
        raise AuthError.missing_token()

    jwt_service = getattr(request.app.state, "jwt_service", None)
    kv = getattr(request.app.state, "kv_storage", None)
    if not jwt_service or not kv:
        raise AuthError.internal("Auth not configured")

    claims = jwt_service.verify_token(token)  # raises AuthError (TokenExpired, InvalidToken)

    user_record = await get_user_by_id(kv, claims.sub)
    if not user_record:
        raise AuthError.user_not_found()
    if not user_record.get("is_active", True):
        raise AuthError.account_inactive()

    return CurrentUser(
        user_id=user_record["user_id"],
        username=user_record.get("username", ""),
        email=user_record.get("email", ""),
        role=user_record.get("role", "user"),
    )


async def get_auth_user(request: Request) -> AuthUser:
    """Extract and verify JWT; return AuthUser (user_id, role, claims) for RBAC (1:1 with Rust extract_user)."""
    authorization = request.headers.get("Authorization")
    if not authorization:
        raise AuthError.missing_token()
    if not authorization.startswith("Bearer "):
        raise AuthError.invalid_authorization_header("Expected 'Bearer <token>'")
    token = authorization[7:].strip()
    if not token:
        raise AuthError.missing_token()

    jwt_service = getattr(request.app.state, "jwt_service", None)
    if not jwt_service:
        raise AuthError.internal("Auth not configured")

    claims = jwt_service.verify_token(token)
    role = Role.parse(claims.role)
    return AuthUser(user_id=claims.sub, role=role, claims=claims)


def require_permission(permission: Permission):
    """Dependency that requires the current user to have the given permission (1:1 with Rust require_permission)."""

    async def _require(request: Request) -> AuthUser:
        rbac = getattr(request.app.state, "rbac_service", None) or RbacService()
        auth_user = await get_auth_user(request)
        auth_user.require_permission(rbac, permission)
        return auth_user

    return _require


async def require_admin(request: Request) -> AuthUser:
    """Dependency that requires Admin role (1:1 with Rust RequireAdmin)."""
    auth_user = await get_auth_user(request)
    if not auth_user.is_admin():
        raise AuthError.forbidden("role:admin")
    return auth_user


async def require_auth(
    auth: AuthContext = Depends(get_optional_auth),
) -> AuthContext:
    """Dependency that returns auth context (optional auth; use get_current_user for required)."""
    return auth
