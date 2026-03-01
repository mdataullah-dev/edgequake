# edgequake.llm.providers.openai_ — OpenAI LLM and Embedding provider (1:1 with Rust OpenAIProvider)

from __future__ import annotations

from typing import Any, Dict, List, Optional

from openai import AsyncOpenAI

from ..error import ApiError, LlmError, from_openai
from ..traits import (
    ChatMessage,
    ChatRole,
    CompletionOptions,
    EmbeddingProvider,
    LLMProvider,
    LLMResponse,
)

# OpenAI embedding API limit (Rust: MAX_EMBEDDING_BATCH_SIZE)
MAX_EMBEDDING_BATCH_SIZE = 2048


def _context_length_for_model(model: str) -> int:
    if "gpt-4.1" in model:
        return 128_000
    if "gpt-4o" in model or "gpt-4-turbo" in model:
        return 128_000
    if "gpt-4-32k" in model:
        return 32_768
    if "gpt-4" in model:
        return 8192
    if "gpt-3.5-turbo-16k" in model:
        return 16_384
    if "gpt-3.5" in model:
        return 4096
    if "o1" in model or "o3" in model:
        return 200_000
    return 8192


def _dimension_for_model(model: str) -> int:
    if "text-embedding-3-large" in model:
        return 3072
    if "text-embedding-3-small" in model or "text-embedding-ada" in model:
        return 1536
    return 1536


class OpenAIProvider:
    """OpenAI LLM and Embedding provider."""

    def __init__(
        self,
        api_key: str,
        *,
        base_url: Optional[str] = None,
        model: Optional[str] = None,
        embedding_model: Optional[str] = None,
        embedding_dimension: Optional[int] = None,
    ) -> None:
        self._client = AsyncOpenAI(api_key=api_key, base_url=base_url or None)
        self._model = model or "gpt-4.1-nano"
        self._embedding_model = embedding_model or "text-embedding-3-small"
        self._max_context_length = _context_length_for_model(self._model)
        self._embedding_dimension = embedding_dimension or _dimension_for_model(
            self._embedding_model
        )

    def with_model(self, model: str) -> "OpenAIProvider":
        self._model = model
        self._max_context_length = _context_length_for_model(model)
        return self

    def with_embedding_model(self, model: str) -> "OpenAIProvider":
        self._embedding_model = model
        self._embedding_dimension = _dimension_for_model(model)
        return self

    def with_embedding_model_and_dimension(self, model: str, dimension: int) -> "OpenAIProvider":
        self._embedding_model = model
        self._embedding_dimension = dimension
        return self

    @staticmethod
    def _role_to_openai(role: ChatRole) -> str:
        return role.value

    # --- LLMProvider ---

    def name(self) -> str:
        return "openai"

    def model(self) -> str:
        return self._model

    def max_context_length(self) -> int:
        return self._max_context_length

    async def complete(self, prompt: str) -> LLMResponse:
        return await self.complete_with_options(prompt, CompletionOptions())

    async def complete_with_options(
        self, prompt: str, options: CompletionOptions
    ) -> LLMResponse:
        messages = []
        if options.system_prompt:
            messages.append({"role": "system", "content": options.system_prompt})
        messages.append({"role": "user", "content": prompt})
        return await self.chat(
            [ChatMessage(ChatRole(m["role"]), m["content"]) for m in messages],
            options,
        )

    async def chat(
        self,
        messages: List[ChatMessage],
        options: Optional[CompletionOptions] = None,
    ) -> LLMResponse:
        opts = options or CompletionOptions()
        openai_messages = [
            {"role": self._role_to_openai(m.role), "content": m.content}
            for m in messages
        ]
        kwargs: Dict[str, Any] = {
            "model": self._model,
            "messages": openai_messages,
        }
        if opts.max_tokens is not None:
            kwargs["max_tokens"] = opts.max_tokens
        if opts.temperature is not None:
            kwargs["temperature"] = opts.temperature
        if opts.stop:
            kwargs["stop"] = opts.stop
        if opts.frequency_penalty is not None:
            kwargs["frequency_penalty"] = opts.frequency_penalty
        if opts.presence_penalty is not None:
            kwargs["presence_penalty"] = opts.presence_penalty
        try:
            resp = await self._client.chat.completions.create(**kwargs)
        except Exception as e:
            raise from_openai(e)
        choice = resp.choices[0] if resp.choices else None
        if not choice:
            raise ApiError("No choices in response")
        content = choice.message.content or ""
        usage = resp.usage
        prompt_tokens = usage.prompt_tokens if usage else 0
        completion_tokens = usage.completion_tokens if usage else 0
        total_tokens = usage.total_tokens if usage else 0
        metadata: Dict[str, Any] = {}
        if resp.id:
            metadata["response_id"] = resp.id
        return LLMResponse(
            content=content,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=total_tokens,
            model=resp.model or self._model,
            finish_reason=choice.finish_reason,
            metadata=metadata,
        )

    async def stream(self, prompt: str):
        try:
            stream = await self._client.chat.completions.create(
                model=self._model,
                messages=[{"role": "user", "content": prompt}],
                stream=True,
            )
            async for chunk in stream:
                if chunk.choices and chunk.choices[0].delta.content:
                    yield chunk.choices[0].delta.content
        except Exception as e:
            raise from_openai(e)

    async def stream_with_options(self, prompt: str, options: CompletionOptions):
        kwargs: Dict[str, Any] = {
            "model": self._model,
            "messages": [{"role": "user", "content": prompt}],
            "stream": True,
        }
        if options.temperature is not None:
            kwargs["temperature"] = options.temperature
        if options.max_tokens is not None:
            kwargs["max_tokens"] = options.max_tokens
        if options.stop:
            kwargs["stop"] = options.stop
        try:
            stream = await self._client.chat.completions.create(**kwargs)
            async for chunk in stream:
                if chunk.choices and chunk.choices[0].delta.content:
                    yield chunk.choices[0].delta.content
        except Exception as e:
            raise from_openai(e)

    def supports_streaming(self) -> bool:
        return True

    def supports_json_mode(self) -> bool:
        return "gpt-4" in self._model or "gpt-3.5-turbo" in self._model

    # --- EmbeddingProvider ---

    def embedding_model(self) -> str:
        return self._embedding_model

    def dimension(self) -> int:
        return self._embedding_dimension

    def max_tokens(self) -> int:
        return 8191

    async def embed(self, texts: List[str]) -> List[List[float]]:
        if not texts:
            return []
        valid_indices_and_texts = [
            (i, t) for i, t in enumerate(texts) if (t or "").strip()
        ]
        if not valid_indices_and_texts:
            return [[0.0] * self._embedding_dimension for _ in texts]
        api_texts = [t for _, t in valid_indices_and_texts]
        all_embeddings: List[List[float]] = []
        for batch in (
            api_texts[i : i + MAX_EMBEDDING_BATCH_SIZE]
            for i in range(0, len(api_texts), MAX_EMBEDDING_BATCH_SIZE)
        ):
            try:
                resp = await self._client.embeddings.create(
                    model=self._embedding_model,
                    input=batch,
                )
            except Exception as e:
                raise from_openai(e)
            sorted_data = sorted(resp.data, key=lambda x: x.index)
            for d in sorted_data:
                all_embeddings.append(d.embedding)
        result = [[0.0] * self._embedding_dimension for _ in texts]
        for (orig_idx, _), emb in zip(valid_indices_and_texts, all_embeddings):
            result[orig_idx] = emb
        return result
