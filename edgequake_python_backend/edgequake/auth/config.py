# edgequake.auth.config — Auth configuration (1:1 with Rust config.rs)

from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass
class AuthConfig:
    """Authentication service configuration (1:1 with Rust AuthConfig)."""

    jwt_secret: str
    jwt_expiry_seconds: int  # JWT access token expiry
    refresh_token_expiry_seconds: int
    api_key_prefix: str
    api_key_length: int
    argon2_memory_cost: int
    argon2_time_cost: int
    argon2_parallelism: int
    max_login_attempts: int
    lockout_duration_seconds: int
    require_email_verification: bool
    default_role: str
    allow_registration: bool

    @classmethod
    def default(cls) -> "AuthConfig":
        return cls(
            jwt_secret="change-me-in-production-256-bit-secret-key",
            jwt_expiry_seconds=24 * 60 * 60,  # 24 hours
            refresh_token_expiry_seconds=30 * 24 * 60 * 60,  # 30 days
            api_key_prefix="sk_",
            api_key_length=32,
            argon2_memory_cost=65536,
            argon2_time_cost=3,
            argon2_parallelism=4,
            max_login_attempts=5,
            lockout_duration_seconds=15 * 60,  # 15 minutes
            require_email_verification=False,
            default_role="user",
            allow_registration=True,
        )

    @classmethod
    def new(cls, jwt_secret: str) -> "AuthConfig":
        c = cls.default()
        c.jwt_secret = jwt_secret
        return c

    @classmethod
    def from_env(cls) -> "AuthConfig":
        cfg = cls.default()
        cfg.jwt_secret = os.environ.get(
            "JWT_SECRET", "change-me-in-production-256-bit-secret-key"
        )
        jwt_hours = 24
        if v := os.environ.get("JWT_EXPIRY_HOURS"):
            try:
                jwt_hours = int(v)
            except ValueError:
                pass
        cfg.jwt_expiry_seconds = jwt_hours * 60 * 60
        refresh_days = 30
        if v := os.environ.get("REFRESH_TOKEN_EXPIRY_DAYS"):
            try:
                refresh_days = int(v)
            except ValueError:
                pass
        cfg.refresh_token_expiry_seconds = refresh_days * 24 * 60 * 60
        cfg.api_key_prefix = os.environ.get("API_KEY_PREFIX", "sk_")
        if v := os.environ.get("MAX_LOGIN_ATTEMPTS"):
            try:
                cfg.max_login_attempts = int(v)
            except ValueError:
                pass
        lockout_min = 15
        if v := os.environ.get("LOCKOUT_DURATION_MINUTES"):
            try:
                lockout_min = int(v)
            except ValueError:
                pass
        cfg.lockout_duration_seconds = lockout_min * 60
        if v := os.environ.get("ALLOW_REGISTRATION"):
            cfg.allow_registration = v.lower() in ("1", "true", "yes")
        return cfg
