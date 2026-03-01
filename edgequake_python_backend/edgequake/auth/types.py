# edgequake.auth.types — Role and auth types (1:1 with Rust types.rs)

from __future__ import annotations

from enum import Enum
from typing import Optional


class Role(str, Enum):
    """User role (1:1 with Rust Role)."""

    ADMIN = "admin"
    USER = "user"
    READONLY = "readonly"

    @classmethod
    def parse(cls, s: str) -> "Role":
        """Parse role from string; defaults to USER if not recognized."""
        return cls.try_parse(s) or cls.USER

    @classmethod
    def try_parse(cls, s: str) -> Optional["Role"]:
        """Try to parse role from string; returns None if not recognized."""
        if not s:
            return None
        lower = s.lower().strip()
        for r in cls:
            if r.value == lower:
                return r
        return None

    def as_str(self) -> str:
        return self.value
