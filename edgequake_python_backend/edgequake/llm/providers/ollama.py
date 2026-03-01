# edgequake.llm.providers.ollama — Ollama LLM and Embedding provider (1:1 with Rust OllamaProvider)

from __future__ import annotations

import json
from typing import Any, Dict, List, Optional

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

DEFAULT_OLLAMA_HOST = "http://localhost:11434"
DEFAULT_OLLAMA_MODEL = "gemma3:12b"
DEFAULT_OLLAMA_EMBEDDING_MODEL = "embeddinggemma:latest"
MAX_EMBEDDING_BATCH_SIZE = 512
EMBEDDING_MAX_CHARS = 2000 * 4  # ~2000 tokens * 4 chars (Rust: embedding_max_tokens: 2000)


class OllamaProvider:
    """Ollama LLM and Embedding provider (local models)."""

    def __init__(
        self,
        host: str = DEFAULT_OLLAMA_HOST,
        model: str = DEFAULT_OLLAMA_MODEL,
        embedding_model: str = DEFAULT_OLLAMA_EMBEDDING_MODEL,
        max_context_length: int = 8192,
        embedding_dimension: int = 768,
        embedding_max_tokens: int = 2000,
    ) -> None:
        self._host = host.rstrip("/")
        self._model = model
        self._embedding_model = embedding_model
        self._max_context_length = max_context_length
        self._embedding_dimension = embedding_dimension
        self._embedding_max_tokens = embedding_max_tokens
        self._client = httpx.AsyncClient(timeout=300.0)

    @classmethod
    def from_env(cls) -> "OllamaProvider":
        import os
        host = os.environ.get("OLLAMA_HOST", DEFAULT_OLLAMA_HOST)
        model = os.environ.get("OLLAMA_MODEL", DEFAULT_OLLAMA_MODEL)
        embedding_model = os.environ.get(
            "OLLAMA_EMBEDDING_MODEL", DEFAULT_OLLAMA_EMBEDDING_MODEL
        )
        return cls(host=host, model=model, embedding_model=embedding_model)

    @classmethod
    def builder(cls) -> "OllamaProviderBuilder":
        return OllamaProviderBuilder()

    def _truncate_for_embedding(self, text: str) -> str:
        if len(text) <= EMBEDDING_MAX_CHARS:
            return text
        return text[:EMBEDDING_MAX_CHARS]

    @staticmethod
    def _role_to_ollama(role: ChatRole) -> str:
        return role.value if role != ChatRole.FUNCTION else "user"

    # --- LLMProvider ---

    def name(self) -> str:
        return "ollama"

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
            messages.append(ChatMessage.system(options.system_prompt))
        messages.append(ChatMessage.user(prompt))
        return await self.chat(messages, options)

    async def chat(
        self,
        messages: List[ChatMessage],
        options: Optional[CompletionOptions] = None,
    ) -> LLMResponse:
        url = f"{self._host}/api/chat"
        opts = options or CompletionOptions()
        body = {
            "model": self._model,
            "messages": [
                {"role": self._role_to_ollama(m.role), "content": m.content}
                for m in messages
            ],
            "stream": False,
            "options": {},
        }
        if opts.temperature is not None:
            body["options"]["temperature"] = opts.temperature
        if opts.max_tokens is not None:
            body["options"]["num_predict"] = opts.max_tokens
        if opts.stop:
            body["options"]["stop"] = opts.stop
        try:
            resp = await self._client.post(url, json=body)
        except Exception as e:
            raise from_httpx(e)
        if resp.status_code != 200:
            raise ApiError(f"Ollama API error ({resp.status_code}): {resp.text}")
        data = resp.json()
        msg = data.get("message", {})
        content = msg.get("content", "")
        model = data.get("model", self._model)
        prompt_eval = data.get("prompt_eval_count", 0) or 0
        eval_count = data.get("eval_count", 0) or 0
        return LLMResponse.new(content, model).with_usage(
            int(prompt_eval), int(eval_count)
        )

    async def stream(self, prompt: str):
        url = f"{self._host}/api/chat"
        body = {
            "model": self._model,
            "messages": [{"role": "user", "content": prompt}],
            "stream": True,
        }
        try:
            async with self._client.stream("POST", url, json=body) as r:
                if r.status_code != 200:
                    raise ApiError(f"Ollama API error ({r.status_code}): {await r.aread()}")
                async for line in r.aiter_lines():
                    if not line:
                        continue
                    try:
                        chunk = json.loads(line)
                        msg = chunk.get("message")
                        if msg and "content" in msg:
                            yield msg["content"]
                    except json.JSONDecodeError:
                        continue
        except httpx.HTTPError as e:
            raise from_httpx(e)

    async def stream_with_options(self, prompt: str, options: CompletionOptions):
        url = f"{self._host}/api/chat"
        body = {
            "model": self._model,
            "messages": [{"role": "user", "content": prompt}],
            "stream": True,
            "options": {},
        }
        if options.temperature is not None:
            body["options"]["temperature"] = options.temperature
        if options.max_tokens is not None:
            body["options"]["num_predict"] = options.max_tokens
        if options.stop:
            body["options"]["stop"] = options.stop
        try:
            async with self._client.stream("POST", url, json=body) as r:
                if r.status_code != 200:
                    raise ApiError(f"Ollama API error ({r.status_code})")
                async for line in r.aiter_lines():
                    if not line:
                        continue
                    try:
                        chunk = json.loads(line)
                        msg = chunk.get("message")
                        if msg and "content" in msg:
                            yield msg["content"]
                    except json.JSONDecodeError:
                        continue
        except httpx.HTTPError as e:
            raise from_httpx(e)

    def supports_streaming(self) -> bool:
        return True

    def supports_json_mode(self) -> bool:
        return False

    # --- EmbeddingProvider ---

    def embedding_model(self) -> str:
        return self._embedding_model

    def dimension(self) -> int:
        return self._embedding_dimension

    def max_tokens(self) -> int:
        return self._embedding_max_tokens

    async def embed(self, texts: List[str]) -> List[List[float]]:
        if not texts:
            return []
        valid_indices_and_texts = [
            (i, t) for i, t in enumerate(texts) if (t or "").strip()
        ]
        if not valid_indices_and_texts:
            return [[0.0] * self._embedding_dimension for _ in texts]
        truncated = [
            self._truncate_for_embedding(t) for _, t in valid_indices_and_texts
        ]
        url = f"{self._host}/api/embed"
        all_embeddings: List[List[float]] = []
        for start in range(0, len(truncated), MAX_EMBEDDING_BATCH_SIZE):
            batch = truncated[start : start + MAX_EMBEDDING_BATCH_SIZE]
            try:
                resp = await self._client.post(
                    url, json={"model": self._embedding_model, "input": batch}
                )
            except Exception as e:
                raise from_httpx(e)
            if resp.status_code != 200:
                raise ApiError(f"Ollama API error ({resp.status_code}): {resp.text}")
            data = resp.json()
            embs = data.get("embeddings", [])
            all_embeddings.extend(embs)
        result = [[0.0] * self._embedding_dimension for _ in texts]
        for (orig_idx, _), emb in zip(valid_indices_and_texts, all_embeddings):
            result[orig_idx] = emb
        return result


class OllamaProviderBuilder:
    """Builder for OllamaProvider (1:1 with Rust OllamaProviderBuilder)."""

    def __init__(self) -> None:
        self._host = DEFAULT_OLLAMA_HOST
        self._model = DEFAULT_OLLAMA_MODEL
        self._embedding_model = DEFAULT_OLLAMA_EMBEDDING_MODEL
        self._max_context_length = 8192
        self._embedding_dimension = 768
        self._embedding_max_tokens = 2000

    def host(self, host: str) -> "OllamaProviderBuilder":
        self._host = host
        return self

    def model(self, model: str) -> "OllamaProviderBuilder":
        self._model = model
        return self

    def embedding_model(self, model: str) -> "OllamaProviderBuilder":
        self._embedding_model = model
        return self

    def embedding_dimension(self, dimension: int) -> "OllamaProviderBuilder":
        self._embedding_dimension = dimension
        return self

    def build(self) -> OllamaProvider:
        return OllamaProvider(
            host=self._host,
            model=self._model,
            embedding_model=self._embedding_model,
            max_context_length=self._max_context_length,
            embedding_dimension=self._embedding_dimension,
            embedding_max_tokens=self._embedding_max_tokens,
        )
