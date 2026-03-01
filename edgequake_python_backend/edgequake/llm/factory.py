# edgequake.llm.factory — Provider factory from environment (1:1 with Rust ProviderFactory)

from __future__ import annotations

import os
from enum import Enum
from typing import List, Tuple

from .error import ConfigError
from .providers.mock_ import MockProvider
from .safety_limits import (
    SafetyLimitedEmbeddingProviderWrapper,
    SafetyLimitedProviderWrapper,
    SafetyLimitsConfig,
)
from .providers.ollama import OllamaProvider
from .providers.openai_ import OpenAIProvider
from .traits import EmbeddingProvider, LLMProvider


class ProviderType(str, Enum):
    """Supported provider types (1:1 with Rust ProviderType)."""

    OPENAI = "openai"
    OLLAMA = "ollama"
    LMSTUDIO = "lmstudio"
    MOCK = "mock"

    @classmethod
    def parse(cls, s: str) -> "ProviderType | None":
        low = (s or "").strip().lower()
        if low == "openai":
            return cls.OPENAI
        if low == "ollama":
            return cls.OLLAMA
        if low in ("lmstudio", "lm-studio", "lm_studio"):
            return cls.LMSTUDIO
        if low == "mock":
            return cls.MOCK
        return None


class ProviderFactory:
    """Create LLM and Embedding providers from environment or explicit config."""

    @classmethod
    def from_env(cls) -> Tuple[LLMProvider, EmbeddingProvider]:
        """Auto-detect providers from environment (1:1 with Rust from_env)."""
        embedding_override = os.environ.get("EDGEQUAKE_EMBEDDING_PROVIDER")
        llm_type_str = os.environ.get("EDGEQUAKE_LLM_PROVIDER")

        if llm_type_str is not None:
            llm_type = ProviderType.parse(llm_type_str)
            if llm_type is None:
                raise ConfigError(
                    f"Unknown LLM provider type: {llm_type_str}. "
                    "Valid options: openai, ollama, lmstudio, mock"
                )
        else:
            has_ollama = "OLLAMA_HOST" in os.environ or "OLLAMA_MODEL" in os.environ
            has_openai = bool(
                os.environ.get("OPENAI_API_KEY", "").strip()
                and os.environ.get("OPENAI_API_KEY") != "test-key"
            )
            if has_ollama:
                llm_type = ProviderType.OLLAMA
            elif "LMSTUDIO_HOST" in os.environ or "LMSTUDIO_MODEL" in os.environ:
                llm_type = ProviderType.LMSTUDIO
            elif has_openai:
                llm_type = ProviderType.OPENAI
            else:
                llm_type = ProviderType.MOCK

        if embedding_override is not None:
            emb_type = ProviderType.parse(embedding_override)
            if emb_type is None:
                raise ConfigError(
                    f"Unknown embedding provider type: {embedding_override}. "
                    "Valid options: openai, ollama, lmstudio, mock"
                )
            return cls._create_hybrid(llm_type, emb_type)

        return cls.create(llm_type)

    @classmethod
    def _create_hybrid(
        cls, llm_type: ProviderType, embedding_type: ProviderType
    ) -> Tuple[LLMProvider, EmbeddingProvider]:
        llm = cls._create_llm(llm_type)
        emb = cls._create_embedding(embedding_type)
        return (llm, emb)

    @classmethod
    def _create_llm(cls, t: ProviderType) -> LLMProvider:
        if t == ProviderType.OPENAI:
            key = os.environ.get("OPENAI_API_KEY")
            if not key or key == "test-key":
                raise ConfigError("OPENAI_API_KEY not set for OpenAI LLM provider")
            return OpenAIProvider(key)
        if t == ProviderType.OLLAMA:
            return OllamaProvider.from_env()
        if t == ProviderType.LMSTUDIO:
            from .providers.lmstudio import LMStudioProvider
            return LMStudioProvider.from_env()
        return MockProvider()

    @classmethod
    def _create_embedding(cls, t: ProviderType) -> EmbeddingProvider:
        if t == ProviderType.OPENAI:
            key = os.environ.get("OPENAI_API_KEY")
            if not key or key == "test-key":
                raise ConfigError("OPENAI_API_KEY not set for OpenAI embedding provider")
            return OpenAIProvider(key)
        if t == ProviderType.OLLAMA:
            return OllamaProvider.from_env()
        if t == ProviderType.LMSTUDIO:
            from .providers.lmstudio import LMStudioProvider
            return LMStudioProvider.from_env()
        return MockProvider()

    @classmethod
    def create(cls, provider_type: ProviderType) -> Tuple[LLMProvider, EmbeddingProvider]:
        """Create (LLM, Embedding) for the given provider type."""
        if provider_type == ProviderType.OPENAI:
            key = os.environ.get("OPENAI_API_KEY")
            if not key or key == "test-key":
                raise ConfigError("OPENAI_API_KEY not set for OpenAI provider")
            p = OpenAIProvider(key)
            return (p, p)
        if provider_type == ProviderType.OLLAMA:
            p = OllamaProvider.from_env()
            return (p, p)
        if provider_type == ProviderType.LMSTUDIO:
            from .providers.lmstudio import LMStudioProvider
            p = LMStudioProvider.from_env()
            return (p, p)
        p = MockProvider()
        return (p, p)

    @classmethod
    def embedding_dimension(cls) -> int:
        """Get embedding dimension for current env configuration."""
        _, emb = cls.from_env()
        return emb.dimension()

    @classmethod
    def create_embedding_provider(
        cls, provider_name: str, model: str, dimension: int
    ) -> EmbeddingProvider:
        """Create embedding provider from workspace config (SPEC-032)."""
        t = ProviderType.parse(provider_name)
        if t is None:
            raise ConfigError(
                f"Unknown embedding provider: {provider_name}. "
                "Valid: openai, ollama, lmstudio, mock"
            )
        if t == ProviderType.OPENAI:
            key = os.environ.get("OPENAI_API_KEY")
            if not key or key == "test-key":
                raise ConfigError(
                    "OPENAI_API_KEY required for OpenAI embedding provider."
                )
            return OpenAIProvider(key).with_embedding_model_and_dimension(
                model, dimension
            )
        if t == ProviderType.OLLAMA:
            host = os.environ.get("OLLAMA_HOST", "http://localhost:11434")
            return OllamaProvider.builder().host(host).embedding_model(
                model
            ).embedding_dimension(dimension).build()
        if t == ProviderType.LMSTUDIO:
            from .providers.lmstudio import LMStudioProvider
            host = os.environ.get("LMSTUDIO_HOST", "http://localhost:1234")
            return LMStudioProvider.builder().host(host).embedding_model(
                model
            ).embedding_dimension(dimension).build()
        return MockProvider()

    @classmethod
    def create_llm_provider(cls, provider_name: str, model: str) -> LLMProvider:
        """Create LLM provider from workspace config (SPEC-032)."""
        t = ProviderType.parse(provider_name)
        if t is None:
            raise ConfigError(
                f"Unknown LLM provider: {provider_name}. "
                "Valid: openai, ollama, lmstudio, mock"
            )
        if t == ProviderType.OPENAI:
            key = os.environ.get("OPENAI_API_KEY")
            if not key or key == "test-key":
                raise ConfigError(
                    "OPENAI_API_KEY required for OpenAI LLM provider."
                )
            return OpenAIProvider(key).with_model(model)
        if t == ProviderType.OLLAMA:
            host = os.environ.get("OLLAMA_HOST", "http://localhost:11434")
            return OllamaProvider.builder().host(host).model(model).build()
        if t == ProviderType.LMSTUDIO:
            from .providers.lmstudio import LMStudioProvider
            host = os.environ.get("LMSTUDIO_HOST", "http://localhost:1234")
            return LMStudioProvider.builder().host(host).model(model).build()
        return MockProvider()

    @staticmethod
    def default_model_for_provider(provider_name: str) -> str:
        """Default model name for a provider (SPEC-032)."""
        low = (provider_name or "").lower()
        if low == "openai":
            return "gpt-4o-mini"
        if low == "ollama":
            return "gemma3:12b"
        if low in ("lmstudio", "lm-studio", "lm_studio"):
            return "gemma2-9b-it"
        if low == "mock":
            return "mock-model"
        return "gpt-4o-mini"

    @classmethod
    def create_safe_llm_provider(
        cls, provider_name: str, model: str
    ) -> LLMProvider:
        """Create safety-limited LLM provider (max_tokens, timeout)."""
        inner = cls.create_llm_provider(provider_name, model)
        config = SafetyLimitsConfig.from_env()
        return SafetyLimitedProviderWrapper(inner, config)

    @classmethod
    def create_safe_embedding_provider(
        cls, provider_name: str, model: str, dimension: int
    ) -> EmbeddingProvider:
        """Create safety-limited embedding provider (timeout)."""
        inner = cls.create_embedding_provider(provider_name, model, dimension)
        config = SafetyLimitsConfig.from_env()
        return SafetyLimitedEmbeddingProviderWrapper(inner, config)
