# edgequake.storage.error — Storage error types (1:1 with Rust edgequake-storage::error)

from __future__ import annotations


class StorageError(Exception):
    """Base for storage errors."""

    def __init__(self, message: str) -> None:
        self.message = message
        super().__init__(message)


class Connection(StorageError):
    """Connection to storage failed (named Connection to match Rust; use 'from edgequake.storage import Connection')."""

    def __str__(self) -> str:
        return f"Connection failed: {self.message}"


class NotFound(StorageError):
    """Record not found."""

    def __str__(self) -> str:
        return f"Record not found: {self.message}"


class AlreadyExists(StorageError):
    """Record already exists."""

    def __str__(self) -> str:
        return f"Record already exists: {self.message}"


class Conflict(StorageError):
    """Conflict (duplicate, constraint violation)."""

    def __str__(self) -> str:
        return f"Conflict: {self.message}"


class InvalidQuery(StorageError):
    """Invalid query."""

    def __str__(self) -> str:
        return f"Invalid query: {self.message}"


class Transaction(StorageError):
    """Transaction failed."""

    def __str__(self) -> str:
        return f"Transaction failed: {self.message}"


class Serialization(StorageError):
    """Serialization/deserialization failed."""

    def __str__(self) -> str:
        return f"Serialization error: {self.message}"


class Database(StorageError):
    """Database-specific error."""

    def __str__(self) -> str:
        return f"Database error: {self.message}"


class NotInitialized(StorageError):
    """Storage not initialized."""

    def __init__(self) -> None:
        super().__init__("Storage not initialized")

    def __str__(self) -> str:
        return "Storage not initialized"


class InvalidConfig(StorageError):
    """Invalid configuration."""

    def __str__(self) -> str:
        return f"Invalid configuration: {self.message}"


class InvalidData(StorageError):
    """Invalid data."""

    def __str__(self) -> str:
        return f"Invalid data: {self.message}"


class Io(StorageError):
    """I/O error (1:1 with Rust StorageError::Io)."""

    def __str__(self) -> str:
        return f"I/O error: {self.message}"
