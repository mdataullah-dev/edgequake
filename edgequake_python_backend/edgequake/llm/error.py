# edgequake.llm.error — LLM error types (1:1 with Rust edgequake-llm::error)

from __future__ import annotations

from typing import Any


class LlmError(Exception):
    """Base for LLM errors. Use specific subclasses or message."""

    def __init__(self, message: str) -> None:
        self.message = message
        super().__init__(message)


class ApiError(LlmError):
    """API error from the provider."""

    def __str__(self) -> str:
        return f"API error: {self.message}"


class RateLimited(LlmError):
    """Rate limit exceeded."""

    def __str__(self) -> str:
        return f"Rate limit exceeded: {self.message}"


class InvalidRequest(LlmError):
    """Invalid request parameters."""

    def __str__(self) -> str:
        return f"Invalid request: {self.message}"


class AuthError(LlmError):
    """Authentication error."""

    def __str__(self) -> str:
        return f"Authentication error: {self.message}"


class TokenLimitExceeded(LlmError):
    """Token limit exceeded."""

    def __init__(self, max_tokens: int, got: int) -> None:
        self.max = max_tokens
        self.got = got
        super().__init__(f"Token limit exceeded: max {max_tokens}, got {got}")

    def __str__(self) -> str:
        return self.message


class ModelNotFound(LlmError):
    """Model not found."""

    def __str__(self) -> str:
        return f"Model not found: {self.message}"


class NetworkError(LlmError):
    """Network error."""

    def __str__(self) -> str:
        return f"Network error: {self.message}"


class SerializationError(LlmError):
    """Serialization/JSON error."""

    def __str__(self) -> str:
        return f"Serialization error: {self.message}"


class ConfigError(LlmError):
    """Configuration error."""

    def __str__(self) -> str:
        return f"Configuration error: {self.message}"


class ProviderError(LlmError):
    """Provider-specific error."""

    def __str__(self) -> str:
        return f"Provider error: {self.message}"


class TimeoutError(LlmError):
    """Request timed out."""

    def __init__(self) -> None:
        super().__init__("Request timed out")

    def __str__(self) -> str:
        return "Request timed out"


class NotSupported(LlmError):
    """Feature not supported."""

    def __str__(self) -> str:
        return f"Not supported: {self.message}"


class UnknownError(LlmError):
    """Unknown error."""

    def __str__(self) -> str:
        return f"Unknown error: {self.message}"


def from_httpx(err: Exception) -> LlmError:
    """Map httpx errors to LlmError (1:1 with Rust From<reqwest::Error>)."""
    msg = str(err).lower()
    if "timeout" in msg or "timed out" in msg:
        return TimeoutError()
    if "connect" in msg or "connection" in msg:
        return NetworkError(f"Connection failed: {err}")
    if "json" in msg or "decode" in msg or "parse" in msg:
        return SerializationError(str(err))
    return NetworkError(str(err))


def from_openai(err: Exception) -> LlmError:
    """Map OpenAI SDK errors to LlmError (1:1 with Rust From<OpenAIError>)."""
    msg = str(err).lower()
    if "rate limit" in msg:
        return RateLimited(str(err))
    if "authentication" in msg or "invalid_api_key" in msg or "invalid key" in msg:
        return AuthError(str(err))
    if "model" in msg and "not found" in msg:
        return ModelNotFound(str(err))
    if "json" in msg or "deserialize" in msg or "parse" in msg:
        return SerializationError(str(err))
    return ApiError(str(err))
