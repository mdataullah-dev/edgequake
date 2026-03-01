# edgequake.auth.password_service — Argon2 password hashing (1:1 with Rust edgequake-auth PasswordService)

from __future__ import annotations

import re
from typing import List

import argon2

from .error import AuthError

# Minimum length and complexity (match Rust validate_password_strength)
MIN_LENGTH = 8
MAX_LENGTH = 128
COMMON_PASSWORDS: List[str] = [
    "password", "password123", "admin", "letmein", "welcome",
    "monkey", "dragon", "master", "qwerty", "login", "abc123",
    "111111", "admin123", "root", "pass", "passw0rd", "mypassword",
]

# Argon2 params (match Rust default; used for needs_rehash)
DEFAULT_MEMORY_COST = 65536
DEFAULT_TIME_COST = 2
DEFAULT_PARALLELISM = 1


class PasswordService:
    """Hash and verify passwords with Argon2id (1:1 with Rust PasswordService)."""

    def __init__(self) -> None:
        self._hasher = argon2.PasswordHasher(
            time_cost=DEFAULT_TIME_COST,
            memory_cost=DEFAULT_MEMORY_COST,
            parallelism=DEFAULT_PARALLELISM,
            hash_len=32,
            salt_len=16,
        )

    def hash_password(self, password: str) -> str:
        """Hash password; raises AuthError (WeakPassword, PasswordHashingFailed) if invalid (1:1 with Rust)."""
        self.validate_password_strength(password)
        try:
            return self._hasher.hash(password)
        except Exception as e:
            raise AuthError.password_hashing_failed(str(e))

    def verify_password(self, password: str, hash_str: str) -> bool:
        """Verify password against hash. Returns True if valid, False otherwise (1:1 with Rust)."""
        try:
            self._hasher.verify(hash_str, password)
            return True
        except argon2.exceptions.VerifyMismatchError:
            return False
        except argon2.exceptions.InvalidHashError:
            return False

    def needs_rehash(self, hash_str: str) -> bool:
        """Return True if hash should be upgraded to current params (1:1 with Rust needs_rehash)."""
        if not hash_str.startswith("$argon2id$"):
            return True
        # Argon2 hash format: $argon2id$v=19$m=65536,t=2,p=1$...
        m = re.search(r"m=(\d+)", hash_str)
        t = re.search(r"t=(\d+)", hash_str)
        p = re.search(r"p=(\d+)", hash_str)
        if m and t and p:
            current_m = int(m.group(1))
            current_t = int(t.group(1))
            current_p = int(p.group(1))
            if current_m < DEFAULT_MEMORY_COST or current_t < DEFAULT_TIME_COST or current_p < DEFAULT_PARALLELISM:
                return True
        return False

    def validate_password_strength(self, password: str) -> None:
        """Raise AuthError.weak_password if password is weak (1:1 with Rust validate_password_strength)."""
        if len(password) < MIN_LENGTH:
            raise AuthError.weak_password("Password must be at least 8 characters")
        if len(password) > MAX_LENGTH:
            raise AuthError.weak_password("Password must be at most 128 characters")
        if not re.search(r"[A-Z]", password):
            raise AuthError.weak_password("Password must contain at least one uppercase letter")
        if not re.search(r"[a-z]", password):
            raise AuthError.weak_password("Password must contain at least one lowercase letter")
        if not re.search(r"\d", password):
            raise AuthError.weak_password("Password must contain at least one digit")
        if not re.search(r"[^A-Za-z0-9]", password):
            raise AuthError.weak_password("Password must contain at least one special character")
        lower = password.lower()
        for common in COMMON_PASSWORDS:
            if common in lower:
                raise AuthError.weak_password("Password is too common")

    def _validate_strength(self, password: str) -> None:
        """Legacy: use validate_password_strength (raises AuthError)."""
        self.validate_password_strength(password)
