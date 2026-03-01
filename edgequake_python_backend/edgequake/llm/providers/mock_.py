# edgequake.llm.providers.mock_ — Mock LLM and Embedding provider (1:1 with Rust MockProvider)

from __future__ import annotations

import asyncio
from typing import List

from ..error import LlmError
from ..traits import (
    ChatMessage,
    CompletionOptions,
    EmbeddingProvider,
    LLMProvider,
    LLMResponse,
)


class MockProvider:
    """Mock LLM and Embedding provider for testing (no API calls)."""

    def __init__(self) -> None:
        self._responses: List[str] = []
        self._embeddings: List[List[float]] = [[0.1] * 1536]

    def add_response(self, response: str) -> None:
        self._responses.append(response)

    def add_embedding(self, embedding: List[float]) -> None:
        self._embeddings.append(embedding)

    # --- LLMProvider ---

    def name(self) -> str:
        return "mock"

    def model(self) -> str:
        return "mock-model"

    def max_context_length(self) -> int:
        return 4096

    async def complete(self, prompt: str) -> LLMResponse:
        content = self._responses.pop(0) if self._responses else "Mock response"
        return LLMResponse.new(content, "mock-model")

    async def complete_with_options(
        self, prompt: str, options: CompletionOptions
    ) -> LLMResponse:
        return await self.complete(prompt)

    async def chat(
        self,
        messages: List[ChatMessage],
        options: CompletionOptions | None = None,
    ) -> LLMResponse:
        return await self.complete("")

    async def stream(self, prompt: str):
        response = await self.complete(prompt)
        yield response.content

    def supports_streaming(self) -> bool:
        return True

    def supports_json_mode(self) -> bool:
        return False

    # --- EmbeddingProvider ---

    def embedding_model(self) -> str:
        return "mock-embedding"

    def dimension(self) -> int:
        return 1536

    def max_tokens(self) -> int:
        return 512

    async def embed(self, texts: List[str]) -> List[List[float]]:
        results: List[List[float]] = []
        for text in texts:
            if (text or "").strip() == "":
                results.append([0.0] * 1536)
            else:
                if self._embeddings:
                    results.append(self._embeddings.pop(0))
                else:
                    results.append([0.1] * 1536)
        return results

    async def embed_one(self, text: str) -> List[float]:
        results = await self.embed([text])
        if not results:
            from ..error import UnknownError
            raise UnknownError("Empty embedding result")
        return results[0]
