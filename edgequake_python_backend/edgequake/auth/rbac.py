# edgequake.auth.rbac — RBAC (1:1 with Rust rbac.rs)

from __future__ import annotations

from enum import Enum
from typing import List, Optional

from .error import AuthError
from .types import Role


class Permission(str, Enum):
    """Available permissions (1:1 with Rust Permission)."""

    DOCUMENT_READ = "document:read"
    DOCUMENT_CREATE = "document:create"
    DOCUMENT_UPDATE = "document:update"
    DOCUMENT_DELETE = "document:delete"

    ENTITY_READ = "entity:read"
    ENTITY_CREATE = "entity:create"
    ENTITY_UPDATE = "entity:update"
    ENTITY_DELETE = "entity:delete"

    RELATIONSHIP_READ = "relationship:read"
    RELATIONSHIP_CREATE = "relationship:create"
    RELATIONSHIP_UPDATE = "relationship:update"
    RELATIONSHIP_DELETE = "relationship:delete"

    QUERY_EXECUTE = "query:execute"
    QUERY_ADVANCED = "query:advanced"

    WORKSPACE_READ = "workspace:read"
    WORKSPACE_CREATE = "workspace:create"
    WORKSPACE_UPDATE = "workspace:update"
    WORKSPACE_DELETE = "workspace:delete"
    WORKSPACE_MANAGE_MEMBERS = "workspace:manage_members"

    USER_READ = "user:read"
    USER_CREATE = "user:create"
    USER_UPDATE = "user:update"
    USER_DELETE = "user:delete"

    API_KEY_READ = "api_key:read"
    API_KEY_CREATE = "api_key:create"
    API_KEY_REVOKE = "api_key:revoke"

    SYSTEM_ADMIN = "system:admin"
    METRICS_READ = "system:metrics"
    AUDIT_LOG_READ = "system:audit_log"

    TASK_READ = "task:read"
    TASK_CREATE = "task:create"
    TASK_CANCEL = "task:cancel"

    def as_str(self) -> str:
        return self.value

    @classmethod
    def parse(cls, s: str) -> Optional["Permission"]:
        for p in cls:
            if p.value == s:
                return p
        return None


# Role -> permissions (1:1 with Rust role_permissions)
_ADMIN_PERMISSIONS: List[Permission] = list(Permission)
_USER_PERMISSIONS: List[Permission] = [
    Permission.DOCUMENT_READ,
    Permission.DOCUMENT_CREATE,
    Permission.DOCUMENT_UPDATE,
    Permission.DOCUMENT_DELETE,
    Permission.ENTITY_READ,
    Permission.ENTITY_CREATE,
    Permission.ENTITY_UPDATE,
    Permission.ENTITY_DELETE,
    Permission.RELATIONSHIP_READ,
    Permission.RELATIONSHIP_CREATE,
    Permission.RELATIONSHIP_UPDATE,
    Permission.RELATIONSHIP_DELETE,
    Permission.QUERY_EXECUTE,
    Permission.QUERY_ADVANCED,
    Permission.WORKSPACE_READ,
    Permission.API_KEY_READ,
    Permission.API_KEY_CREATE,
    Permission.API_KEY_REVOKE,
    Permission.TASK_READ,
    Permission.TASK_CREATE,
    Permission.TASK_CANCEL,
]
_READONLY_PERMISSIONS: List[Permission] = [
    Permission.DOCUMENT_READ,
    Permission.ENTITY_READ,
    Permission.RELATIONSHIP_READ,
    Permission.QUERY_EXECUTE,
    Permission.WORKSPACE_READ,
    Permission.API_KEY_READ,
    Permission.TASK_READ,
]


class RbacService:
    """RBAC service (1:1 with Rust RbacService)."""

    def __init__(self) -> None:
        pass

    def role_permissions(self, role: Role) -> List[Permission]:
        if role == Role.ADMIN:
            return list(_ADMIN_PERMISSIONS)
        if role == Role.USER:
            return list(_USER_PERMISSIONS)
        return list(_READONLY_PERMISSIONS)

    def has_permission(self, role: Role, permission: Permission) -> bool:
        return permission in self.role_permissions(role)

    def has_all_permissions(self, role: Role, permissions: List[Permission]) -> bool:
        perms = set(self.role_permissions(role))
        return all(p in perms for p in permissions)

    def has_any_permission(self, role: Role, permissions: List[Permission]) -> bool:
        perms = set(self.role_permissions(role))
        return any(p in perms for p in permissions)

    def require_role(self, role: Role, required: Role) -> None:
        """Raises AuthError if role does not meet required (Admin > User > Readonly)."""
        if required == Role.READONLY:
            return
        if required == Role.USER:
            if role in (Role.ADMIN, Role.USER):
                return
        if required == Role.ADMIN:
            if role == Role.ADMIN:
                return
        raise AuthError.forbidden(f"role:{required.as_str()}")

    def require_permission(self, role: Role, permission: Permission) -> None:
        if not self.has_permission(role, permission):
            raise AuthError.forbidden(permission.as_str())

    def require_all_permissions(self, role: Role, permissions: List[Permission]) -> None:
        for p in permissions:
            if not self.has_permission(role, p):
                raise AuthError.forbidden(p.as_str())

    def require_any_permission(self, role: Role, permissions: List[Permission]) -> None:
        if not self.has_any_permission(role, permissions):
            names = " | ".join(p.as_str() for p in permissions)
            raise AuthError.forbidden(names)

    def can_manage_role(self, manager_role: Role, target_role: Role) -> bool:
        if manager_role == Role.ADMIN:
            return True
        if manager_role == Role.USER:
            return target_role == Role.READONLY
        return False

    def validate_api_key_scopes(
        self, scopes: List[str], permission: Permission
    ) -> None:
        """Raises AuthError.insufficient_scope if scopes don't cover permission."""
        perm_str = permission.as_str()
        for scope in scopes:
            if scope == "*" or scope == perm_str:
                return
            if scope.endswith(":*"):
                category = scope[:-2]
                if perm_str.startswith(category):
                    return
        raise AuthError.insufficient_scope(perm_str)
