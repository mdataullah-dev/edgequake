# edgequake.llm.safety_limits — Safety-limited provider wrappers (1:1 with Rust safety_limits)

from __future__ import annotations

import asyncio
import logging
import os
from typing import Any, AsyncIterator, List, Optional

from .error import TimeoutError
from .traits import (
    ChatMessage,
    CompletionOptions,
    EmbeddingProvider,
    LLMProvider,
    LLMResponse,
)

logger = logging.getLogger(__name__)

DEFAULT_MAX_TOKENS = 8192
DEFAULT_TIMEOUT_SECS = 600
ABSOLUTE_MAX_TOKENS = 32768
MINIMUM_TIMEOUT_SECS = 10
MAXIMUM_TIMEOUT_SECS = 600


class SafetyLimitsConfig:
    """Configuration for safety limits (max_tokens, timeout)."""

    __slots__ = ("max_tokens", "timeout_secs", "log_enforcement")

    def __init__(
        self,
        max_tokens: int = DEFAULT_MAX_TOKENS,
        timeout_secs: float = DEFAULT_TIMEOUT_SECS,
        log_enforcement: bool = True,
    ) -> None:
        self.max_tokens = min(max(1, max_tokens), ABSOLUTE_MAX_TOKENS)
        self.timeout_secs = min(
            max(MINIMUM_TIMEOUT_SECS, int(timeout_secs)), MAXIMUM_TIMEOUT_SECS
        )
        self.log_enforcement = log_enforcement

    @classmethod
    def from_env(cls) -> "SafetyLimitsConfig":
        max_tokens = DEFAULT_MAX_TOKENS
        timeout_secs = DEFAULT_TIMEOUT_SECS
        v = os.environ.get("EDGEQUAKE_LLM_MAX_TOKENS")
        if v is not None:
            try:
                max_tokens = min(max(1, int(v)), ABSOLUTE_MAX_TOKENS)
            except ValueError:
                pass
        v = os.environ.get("EDGEQUAKE_LLM_TIMEOUT_SECS")
        if v is not None:
            try:
                timeout_secs = min(
                    max(MINIMUM_TIMEOUT_SECS, int(v)), MAXIMUM_TIMEOUT_SECS
                )
            except ValueError:
                pass
        return cls(max_tokens=max_tokens, timeout_secs=timeout_secs)

    @classmethod
    def strict(cls) -> "SafetyLimitsConfig":
        return cls(max_tokens=1024, timeout_secs=30)

    @classmethod
    def permissive(cls) -> "SafetyLimitsConfig":
        return cls(max_tokens=ABSOLUTE_MAX_TOKENS, timeout_secs=MAXIMUM_TIMEOUT_SECS)


class SafetyLimitedProviderWrapper:
    """Wraps an LLMProvider with max_tokens and timeout enforcement."""

    def __init__(
        self, inner: LLMProvider, config: SafetyLimitsConfig
    ) -> None:
        self._inner = inner
        self._config = config

    def _apply_token_limit(self, options: CompletionOptions) -> CompletionOptions:
        requested = options.max_tokens or self._config.max_tokens
        effective = min(requested, self._config.max_tokens)
        if requested != effective and self._config.log_enforcement:
            logger.warning(
                "Safety limit: max_tokens clamped from %s to %s",
                requested,
                effective,
            )
        return CompletionOptions(
            max_tokens=effective,
            temperature=options.temperature,
            top_p=options.top_p,
            stop=options.stop,
            frequency_penalty=options.frequency_penalty,
            presence_penalty=options.presence_penalty,
            response_format=options.response_format,
            system_prompt=options.system_prompt,
        )

    def name(self) -> str:
        return self._inner.name()

    def model(self) -> str:
        return self._inner.model()

    def max_context_length(self) -> int:
        return self._inner.max_context_length()

    async def complete(self, prompt: str) -> LLMResponse:
        opts = CompletionOptions(max_tokens=self._config.max_tokens)
        return await self.complete_with_options(prompt, opts)

    async def complete_with_options(
        self, prompt: str, options: CompletionOptions
    ) -> LLMResponse:
        safe_opts = self._apply_token_limit(options)
        try:
            return await asyncio.wait_for(
                self._inner.complete_with_options(prompt, safe_opts),
                timeout=self._config.timeout_secs,
            )
        except asyncio.TimeoutError:
            if self._config.log_enforcement:
                logger.error(
                    "Safety limit: LLM request timed out (timeout_secs=%s)",
                    self._config.timeout_secs,
                )
            raise TimeoutError()

    async def chat(
        self,
        messages: List[ChatMessage],
        options: Optional[CompletionOptions] = None,
    ) -> LLMResponse:
        default_opts = CompletionOptions(max_tokens=self._config.max_tokens)
        safe_opts = self._apply_token_limit(options or default_opts)
        try:
            return await asyncio.wait_for(
                self._inner.chat(messages, safe_opts),
                timeout=self._config.timeout_secs,
            )
        except asyncio.TimeoutError:
            if self._config.log_enforcement:
                logger.error(
                    "Safety limit: LLM chat request timed out (timeout_secs=%s)",
                    self._config.timeout_secs,
                )
            raise TimeoutError()

    async def stream(self, prompt: str) -> AsyncIterator[str]:
        it = self._inner.stream(prompt)
        try:
            first = await asyncio.wait_for(
                it.__anext__(), timeout=self._config.timeout_secs
            )
        except StopAsyncIteration:
            return
        except asyncio.TimeoutError:
            if self._config.log_enforcement:
                logger.error(
                    "Safety limit: LLM stream request timed out (timeout_secs=%s)",
                    self._config.timeout_secs,
                )
            raise TimeoutError()
        yield first
        async for chunk in it:
            yield chunk

    async def stream_with_options(
        self, prompt: str, options: CompletionOptions
    ) -> AsyncIterator[str]:
        safe_opts = self._apply_token_limit(options)
        it = self._inner.stream_with_options(prompt, safe_opts)
        try:
            first = await asyncio.wait_for(
                it.__anext__(), timeout=self._config.timeout_secs
            )
        except StopAsyncIteration:
            return
        except asyncio.TimeoutError:
            if self._config.log_enforcement:
                logger.error(
                    "Safety limit: LLM stream request timed out (timeout_secs=%s)",
                    self._config.timeout_secs,
                )
            raise TimeoutError()
        yield first
        async for chunk in it:
            yield chunk

    def supports_streaming(self) -> bool:
        return self._inner.supports_streaming()

    def supports_json_mode(self) -> bool:
        return self._inner.supports_json_mode()


class SafetyLimitedEmbeddingProviderWrapper:
    """Wraps an EmbeddingProvider with timeout enforcement."""

    def __init__(
        self, inner: EmbeddingProvider, config: SafetyLimitsConfig
    ) -> None:
        self._inner = inner
        self._config = config

    def name(self) -> str:
        return self._inner.name()

    def model(self) -> str:
        return self._inner.model()

    def dimension(self) -> int:
        return self._inner.dimension()

    def max_tokens(self) -> int:
        return self._inner.max_tokens()

    async def embed(self, texts: List[str]) -> List[List[float]]:
        try:
            return await asyncio.wait_for(
                self._inner.embed(texts),
                timeout=self._config.timeout_secs,
            )
        except asyncio.TimeoutError:
            if self._config.log_enforcement:
                logger.error(
                    "Safety limit: Embedding request timed out (timeout_secs=%s, text_count=%s)",
                    self._config.timeout_secs,
                    len(texts),
                )
            raise TimeoutError()

    async def embed_one(self, text: str) -> List[float]:
        results = await self.embed([text])
        if not results:
            from .error import UnknownError
            raise UnknownError("Empty embedding result")
        return results[0]
