# edgequake.auth — Authentication dependency and middleware (1:1 with Rust edgequake-auth)

from .config import AuthConfig
from .dependency import (
    AuthContext,
    AuthUser,
    CurrentUser,
    get_auth_user,
    get_current_user,
    get_optional_auth,
    require_admin,
    require_auth,
    require_permission,
)
from .error import AuthError, AuthErrorResponse
from .jwt_service import JwtClaims, JwtService, create_jwt_service_from_env
from .password_service import PasswordService
from .rbac import Permission, RbacService
from .types import Role

__all__ = [
    "AuthConfig",
    "AuthContext",
    "AuthError",
    "AuthErrorResponse",
    "AuthUser",
    "CurrentUser",
    "JwtClaims",
    "JwtService",
    "PasswordService",
    "Permission",
    "Role",
    "RbacService",
    "create_jwt_service_from_env",
    "get_auth_user",
    "get_current_user",
    "get_optional_auth",
    "require_admin",
    "require_auth",
    "require_permission",
]
