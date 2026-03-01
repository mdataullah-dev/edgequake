# edgequake.llm.traits — LLM and Embedding provider abstractions (1:1 with Rust traits)

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, AsyncIterator, Dict, List, Optional, Protocol, runtime_checkable

from .error import LlmError, NotSupported


@dataclass
class LLMResponse:
    """Response from an LLM completion (1:1 with Rust LLMResponse)."""

    content: str
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    model: str = ""
    finish_reason: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)

    @classmethod
    def new(cls, content: str, model: str) -> "LLMResponse":
        return cls(content=content, model=model)

    def with_usage(self, prompt: int, completion: int) -> "LLMResponse":
        self.prompt_tokens = prompt
        self.completion_tokens = completion
        self.total_tokens = prompt + completion
        return self

    def with_finish_reason(self, reason: str) -> "LLMResponse":
        self.finish_reason = reason
        return self


@dataclass
class CompletionOptions:
    """Options for LLM completion (1:1 with Rust CompletionOptions)."""

    max_tokens: Optional[int] = None
    temperature: Optional[float] = None
    top_p: Optional[float] = None
    stop: Optional[List[str]] = None
    frequency_penalty: Optional[float] = None
    presence_penalty: Optional[float] = None
    response_format: Optional[str] = None
    system_prompt: Optional[str] = None

    @classmethod
    def with_temperature(cls, temperature: float) -> "CompletionOptions":
        return cls(temperature=temperature)

    @classmethod
    def json_mode(cls) -> "CompletionOptions":
        return cls(response_format="json_object")


class ChatRole(str, Enum):
    """Role of a chat message (1:1 with Rust ChatRole)."""

    SYSTEM = "system"
    USER = "user"
    ASSISTANT = "assistant"
    FUNCTION = "function"


@dataclass
class ChatMessage:
    """A message in a chat conversation (1:1 with Rust ChatMessage)."""

    role: ChatRole
    content: str
    name: Optional[str] = None

    @classmethod
    def system(cls, content: str) -> "ChatMessage":
        return cls(role=ChatRole.SYSTEM, content=content)

    @classmethod
    def user(cls, content: str) -> "ChatMessage":
        return cls(role=ChatRole.USER, content=content)

    @classmethod
    def assistant(cls, content: str) -> "ChatMessage":
        return cls(role=ChatRole.ASSISTANT, content=content)

    @classmethod
    def function(cls, content: str, name: Optional[str] = None) -> "ChatMessage":
        return cls(role=ChatRole.FUNCTION, content=content, name=name)


@runtime_checkable
class LLMProvider(Protocol):
    """Protocol for LLM providers (1:1 with Rust LLMProvider trait)."""

    def name(self) -> str: ...
    def model(self) -> str: ...
    def max_context_length(self) -> int: ...

    async def complete(self, prompt: str) -> LLMResponse: ...
    async def complete_with_options(
        self, prompt: str, options: CompletionOptions
    ) -> LLMResponse: ...
    async def chat(
        self,
        messages: List[ChatMessage],
        options: Optional[CompletionOptions] = None,
    ) -> LLMResponse: ...

    async def stream(self, prompt: str) -> AsyncIterator[str]:
        """Yield content chunks. Raises LlmError on failure."""
        raise NotSupported("Streaming not supported")

    async def stream_with_options(
        self, prompt: str, options: CompletionOptions
    ) -> AsyncIterator[str]:
        """Default: delegate to stream()."""
        async for chunk in self.stream(prompt):
            yield chunk

    def supports_streaming(self) -> bool:
        return False

    def supports_json_mode(self) -> bool:
        return False


class StreamOrComplete:
    """Result of stream_with_fallback: either stream chunks or full response."""

    __slots__ = ("_stream", "_complete")

    def __init__(
        self,
        stream: Optional[AsyncIterator[str]] = None,
        complete: Optional[LLMResponse] = None,
    ) -> None:
        self._stream = stream
        self._complete = complete

    @classmethod
    def stream(cls, it: AsyncIterator[str]) -> "StreamOrComplete":
        return cls(stream=it, complete=None)

    @classmethod
    def complete(cls, response: LLMResponse) -> "StreamOrComplete":
        return cls(stream=None, complete=response)

    def is_stream(self) -> bool:
        return self._stream is not None

    def is_complete(self) -> bool:
        return self._complete is not None


@runtime_checkable
class EmbeddingProvider(Protocol):
    """Protocol for embedding providers (1:1 with Rust EmbeddingProvider trait)."""

    def name(self) -> str: ...
    def model(self) -> str: ...
    def dimension(self) -> int: ...
    def max_tokens(self) -> int: ...

    async def embed(self, texts: List[str]) -> List[List[float]]: ...

    async def embed_one(self, text: str) -> List[float]:
        """Default: embed single text."""
        results = await self.embed([text])
        if not results:
            from .error import UnknownError
            raise UnknownError("Empty embedding result")
        return results[0]


async def stream_with_fallback(
    provider: LLMProvider, prompt: str
) -> StreamOrComplete:
    """Attempt streaming; fall back to complete() if not supported (Rust default impl).
    When streaming is supported and stream() succeeds, returns Stream(iterator) without consuming it."""
    if not provider.supports_streaming():
        return StreamOrComplete.complete(await provider.complete(prompt))
    try:
        return StreamOrComplete.stream(provider.stream(prompt))
    except NotSupported:
        return StreamOrComplete.complete(await provider.complete(prompt))
    except LlmError as e:
        err_msg = str(e).lower()
        if "stream" in err_msg or "sse" in err_msg or "not supported" in err_msg:
            return StreamOrComplete.complete(await provider.complete(prompt))
        raise
