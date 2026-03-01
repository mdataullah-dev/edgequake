# edgequake.llm.providers.lmstudio — LM Studio provider (OpenAI-compatible API, 1:1 with Rust LMStudioProvider)

from __future__ import annotations

import json
import os
from typing import Any, AsyncIterator, Dict, List, Optional

import httpx

from ..error import ApiError, LlmError, NetworkError, from_httpx
from ..traits import (
    ChatMessage,
    ChatRole,
    CompletionOptions,
    EmbeddingProvider,
    LLMProvider,
    LLMResponse,
)

DEFAULT_LMSTUDIO_HOST = "http://localhost:1234"
DEFAULT_LMSTUDIO_MODEL = "gemma2-9b-it"
DEFAULT_LMSTUDIO_EMBEDDING_MODEL = "nomic-embed-text-v1.5"
DEFAULT_LMSTUDIO_EMBEDDING_DIM = 768
MAX_EMBEDDING_BATCH_SIZE = 2048


def _api_base(host: str) -> str:
    if host.rstrip("/").endswith("/v1"):
        return host.rstrip("/")
    return f"{host.rstrip('/')}/v1"


class LMStudioProvider:
    """LM Studio LLM and Embedding provider (OpenAI-compatible /v1/chat/completions, /v1/embeddings)."""

    def __init__(
        self,
        host: str = DEFAULT_LMSTUDIO_HOST,
        model: str = DEFAULT_LMSTUDIO_MODEL,
        embedding_model: str = DEFAULT_LMSTUDIO_EMBEDDING_MODEL,
        max_context_length: int = 8192,
        embedding_dimension: int = DEFAULT_LMSTUDIO_EMBEDDING_DIM,
    ) -> None:
        self._host = host.rstrip("/")
        self._model = model
        self._embedding_model = embedding_model
        self._max_context_length = max_context_length
        self._embedding_dimension = embedding_dimension
        self._client = httpx.AsyncClient(timeout=300.0)

    def _base(self) -> str:
        return _api_base(self._host)

    @classmethod
    def from_env(cls) -> "LMStudioProvider":
        host = os.environ.get("LMSTUDIO_HOST", DEFAULT_LMSTUDIO_HOST)
        model = os.environ.get("LMSTUDIO_MODEL", DEFAULT_LMSTUDIO_MODEL)
        emb_model = os.environ.get(
            "LMSTUDIO_EMBEDDING_MODEL", DEFAULT_LMSTUDIO_EMBEDDING_MODEL
        )
        emb_dim = int(
            os.environ.get("LMSTUDIO_EMBEDDING_DIM", DEFAULT_LMSTUDIO_EMBEDDING_DIM)
        )
        return cls(
            host=host,
            model=model,
            embedding_model=emb_model,
            embedding_dimension=emb_dim,
        )

    @classmethod
    def builder(cls) -> "LMStudioProviderBuilder":
        return LMStudioProviderBuilder()

    @staticmethod
    def _role_to_str(role: ChatRole) -> str:
        return role.value

    # --- LLMProvider ---

    def name(self) -> str:
        return "lmstudio"

    def model(self) -> str:
        return self._model

    def max_context_length(self) -> int:
        return self._max_context_length

    async def complete(self, prompt: str) -> LLMResponse:
        return await self.complete_with_options(prompt, CompletionOptions())

    async def complete_with_options(
        self, prompt: str, options: CompletionOptions
    ) -> LLMResponse:
        messages = [ChatMessage.user(prompt)]
        if options.system_prompt:
            messages.insert(0, ChatMessage.system(options.system_prompt))
        return await self.chat(messages, options)

    async def chat(
        self,
        messages: List[ChatMessage],
        options: Optional[CompletionOptions] = None,
    ) -> LLMResponse:
        opts = options or CompletionOptions()
        api_messages = [
            {"role": self._role_to_str(m.role), "content": m.content}
            for m in messages
        ]
        body: Dict[str, Any] = {
            "model": self._model,
            "messages": api_messages,
            "stream": False,
        }
        if opts.temperature is not None:
            body["temperature"] = opts.temperature
        if opts.max_tokens is not None:
            body["max_tokens"] = opts.max_tokens
        if opts.stop:
            body["stop"] = opts.stop

        url = f"{self._base()}/chat/completions"
        try:
            resp = await self._client.post(url, json=body)
        except Exception as e:
            raise from_httpx(e)

        if not resp.is_success:
            text = resp.text
            try:
                data = resp.json()
                msg = data.get("error", {}).get("message", text)
            except Exception:
                msg = text
            raise ApiError(f"LM Studio API error ({resp.status_code}): {msg}")

        data = resp.json()
        choices = data.get("choices", [])
        content = (
            choices[0].get("message", {}).get("content", "")
            if choices
            else ""
        )
        usage = data.get("usage", {})
        prompt_tokens = usage.get("prompt_tokens", 0) or 0
        completion_tokens = usage.get("completion_tokens", 0) or 0
        finish_reason = choices[0].get("finish_reason") if choices else None
        r = LLMResponse.new(content, self._model).with_usage(
            prompt_tokens, completion_tokens
        )
        if finish_reason:
            r.with_finish_reason(finish_reason)
        return r

    async def stream(self, prompt: str) -> AsyncIterator[str]:
        async for chunk in self.stream_with_options(prompt, CompletionOptions()):
            yield chunk

    async def stream_with_options(
        self, prompt: str, options: CompletionOptions
    ) -> AsyncIterator[str]:
        body = {
            "model": self._model,
            "messages": [{"role": "user", "content": prompt}],
            "stream": True,
            "temperature": options.temperature,
            "max_tokens": options.max_tokens,
            "stop": options.stop,
        }
        url = f"{self._base()}/chat/completions"
        try:
            async with self._client.stream("POST", url, json=body) as r:
                if not r.is_success:
                    raise ApiError(
                        f"LM Studio API error ({r.status_code}): {await r.aread()}"
                    )
                async for line in r.aiter_lines():
                    line = (line or "").strip()
                    if not line or not line.startswith("data:"):
                        continue
                    json_str = line[5:].strip()
                    if json_str == "[DONE]":
                        continue
                    try:
                        chunk = json.loads(json_str)
                        choices = chunk.get("choices", [])
                        if choices and choices[0].get("delta", {}).get("content"):
                            yield choices[0]["delta"]["content"]
                    except json.JSONDecodeError:
                        continue
        except httpx.HTTPError as e:
            raise from_httpx(e)

    def supports_streaming(self) -> bool:
        return True

    def supports_json_mode(self) -> bool:
        return True

    # --- EmbeddingProvider ---

    def embedding_model(self) -> str:
        return self._embedding_model

    def dimension(self) -> int:
        return self._embedding_dimension

    def max_tokens(self) -> int:
        return 8192

    async def embed(self, texts: List[str]) -> List[List[float]]:
        if not texts:
            return []
        valid = [(i, t) for i, t in enumerate(texts) if (t or "").strip()]
        if not valid:
            return [[0.0] * self._embedding_dimension for _ in texts]
        api_texts = [t for _, t in valid]
        url = f"{self._base()}/embeddings"
        all_embeddings: List[List[float]] = []
        for start in range(0, len(api_texts), MAX_EMBEDDING_BATCH_SIZE):
            batch = api_texts[start : start + MAX_EMBEDDING_BATCH_SIZE]
            try:
                resp = await self._client.post(
                    url, json={"model": self._embedding_model, "input": batch}
                )
            except Exception as e:
                raise from_httpx(e)
            if not resp.is_success:
                text = resp.text
                try:
                    err = resp.json()
                    msg = err.get("error", {}).get("message", text)
                except Exception:
                    msg = text
                raise ApiError(f"LM Studio embedding API error ({resp.status_code}): {msg}")
            data = resp.json()
            for d in sorted(data.get("data", []), key=lambda x: x.get("index", 0)):
                all_embeddings.append(d.get("embedding", []))
        result = [[0.0] * self._embedding_dimension for _ in texts]
        for (orig_idx, _), emb in zip(valid, all_embeddings):
            result[orig_idx] = emb
        return result


class LMStudioProviderBuilder:
    """Builder for LMStudioProvider (1:1 with Rust LMStudioProviderBuilder)."""

    def __init__(self) -> None:
        self._host = DEFAULT_LMSTUDIO_HOST
        self._model = DEFAULT_LMSTUDIO_MODEL
        self._embedding_model = DEFAULT_LMSTUDIO_EMBEDDING_MODEL
        self._max_context_length = 8192
        self._embedding_dimension = DEFAULT_LMSTUDIO_EMBEDDING_DIM

    def host(self, host: str) -> "LMStudioProviderBuilder":
        self._host = host
        return self

    def model(self, model: str) -> "LMStudioProviderBuilder":
        self._model = model
        return self

    def embedding_model(self, model: str) -> "LMStudioProviderBuilder":
        self._embedding_model = model
        return self

    def max_context_length(self, length: int) -> "LMStudioProviderBuilder":
        self._max_context_length = length
        return self

    def embedding_dimension(self, dimension: int) -> "LMStudioProviderBuilder":
        self._embedding_dimension = dimension
        return self

    def build(self) -> LMStudioProvider:
        return LMStudioProvider(
            host=self._host,
            model=self._model,
            embedding_model=self._embedding_model,
            max_context_length=self._max_context_length,
            embedding_dimension=self._embedding_dimension,
        )
