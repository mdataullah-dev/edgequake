# edgequake.auth.error — Auth errors and response format (1:1 with Rust error.rs)

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional


@dataclass
class AuthErrorResponse:
    """API error response format (1:1 with Rust AuthErrorResponse)."""
    error: str
    message: str
    details: Optional[str] = None


class AuthError(Exception):
    """Authentication/authorization error (1:1 with Rust AuthError)."""

    def __init__(
        self,
        message: str,
        *,
        error_code: str = "internal_error",
        status_code: int = 500,
    ):
        super().__init__(message)
        self._message = message
        self._error_code = error_code
        self._status_code = status_code

    def status_code(self) -> int:
        return self._status_code

    def error_code(self) -> str:
        return self._error_code

    def to_response(self) -> AuthErrorResponse:
        return AuthErrorResponse(error=self._error_code, message=self._message)

    # Factory constructors matching Rust variants
    @classmethod
    def invalid_credentials(cls) -> "AuthError":
        return cls("Invalid credentials", error_code="invalid_credentials", status_code=401)

    @classmethod
    def token_expired(cls) -> "AuthError":
        return cls("Token expired", error_code="token_expired", status_code=401)

    @classmethod
    def invalid_token(cls, reason: str) -> "AuthError":
        return cls(f"Invalid token: {reason}", error_code="invalid_token", status_code=401)

    @classmethod
    def missing_token(cls) -> "AuthError":
        return cls("Missing authentication token", error_code="missing_token", status_code=401)

    @classmethod
    def missing_auth(cls) -> "AuthError":
        return cls("Authentication required", error_code="missing_auth", status_code=401)

    @classmethod
    def invalid_authorization_header(cls, reason: str) -> "AuthError":
        return cls(
            f"Invalid Authorization header: {reason}",
            error_code="invalid_authorization_header",
            status_code=400,
        )

    @classmethod
    def forbidden(cls, required_permission: str) -> "AuthError":
        return cls(
            f"Permission denied: {required_permission}",
            error_code="forbidden",
            status_code=403,
        )

    @classmethod
    def missing_api_key(cls) -> "AuthError":
        return cls("Missing API key", error_code="missing_api_key", status_code=401)

    @classmethod
    def user_not_found(cls) -> "AuthError":
        return cls("User not found", error_code="user_not_found", status_code=404)

    @classmethod
    def account_inactive(cls) -> "AuthError":
        return cls("Account is inactive", error_code="account_inactive", status_code=403)

    @classmethod
    def invalid_api_key(cls) -> "AuthError":
        return cls("Invalid API key", error_code="invalid_api_key", status_code=401)

    @classmethod
    def api_key_expired(cls) -> "AuthError":
        return cls("API key expired", error_code="api_key_expired", status_code=401)

    @classmethod
    def insufficient_scope(cls, required: str) -> "AuthError":
        return cls(
            f"Insufficient scope: requires {required}",
            error_code="insufficient_scope",
            status_code=403,
        )

    @classmethod
    def rate_limit_exceeded(cls) -> "AuthError":
        return cls("Rate limit exceeded", error_code="rate_limit_exceeded", status_code=429)

    @classmethod
    def account_locked(cls) -> "AuthError":
        return cls(
            "Too many login attempts, account locked",
            error_code="account_locked",
            status_code=403,
        )

    @classmethod
    def weak_password(cls, reason: str) -> "AuthError":
        return cls(
            f"Password too weak: {reason}",
            error_code="weak_password",
            status_code=400,
        )

    @classmethod
    def password_hashing_failed(cls, reason: str) -> "AuthError":
        return cls(
            f"Password hashing failed: {reason}",
            error_code="password_hashing_failed",
            status_code=500,
        )

    @classmethod
    def token_generation_failed(cls, reason: str) -> "AuthError":
        return cls(
            f"Token generation failed: {reason}",
            error_code="token_generation_failed",
            status_code=500,
        )

    @classmethod
    def password_error(cls, msg: str) -> "AuthError":
        return cls(f"Password hashing error: {msg}", error_code="password_error", status_code=500)

    @classmethod
    def jwt_error(cls, msg: str) -> "AuthError":
        return cls(f"JWT error: {msg}", error_code="jwt_error", status_code=500)

    @classmethod
    def database_error(cls, msg: str) -> "AuthError":
        return cls(f"Database error: {msg}", error_code="database_error", status_code=500)

    @classmethod
    def internal(cls, msg: str) -> "AuthError":
        return cls(f"Internal error: {msg}", error_code="internal_error", status_code=500)

    @classmethod
    def tenant_not_found(cls) -> "AuthError":
        return cls("Tenant not found", error_code="tenant_not_found", status_code=404)

    @classmethod
    def workspace_not_found(cls) -> "AuthError":
        return cls("Workspace not found", error_code="workspace_not_found", status_code=404)

    @classmethod
    def not_tenant_member(cls) -> "AuthError":
        return cls("Not a member of this tenant", error_code="not_tenant_member", status_code=403)

    @classmethod
    def tenant_limit_exceeded(cls, limit: str) -> "AuthError":
        return cls(
            f"Tenant limit exceeded: {limit}",
            error_code="tenant_limit_exceeded",
            status_code=402,
        )
