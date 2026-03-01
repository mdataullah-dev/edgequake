# edgequake.llm — LLM and Embedding provider abstraction (1:1 with edgequake-llm)

from .error import (
    ApiError,
    AuthError,
    ConfigError,
    InvalidRequest,
    LlmError,
    ModelNotFound,
    NetworkError,
    NotSupported,
    ProviderError,
    RateLimited,
    SerializationError,
    TokenLimitExceeded,
    TimeoutError,
    UnknownError,
)
from .factory import ProviderFactory, ProviderType
from .providers import LMStudioProvider, MockProvider, OpenAIProvider, OllamaProvider
from .safety_limits import (
    SafetyLimitedEmbeddingProviderWrapper,
    SafetyLimitedProviderWrapper,
    SafetyLimitsConfig,
)
from .tokenizer import Tokenizer
from .traits import (
    ChatMessage,
    ChatRole,
    CompletionOptions,
    EmbeddingProvider,
    LLMProvider,
    LLMResponse,
    StreamOrComplete,
    stream_with_fallback,
)

__all__ = [
    "ApiError",
    "AuthError",
    "ChatMessage",
    "ChatRole",
    "CompletionOptions",
    "ConfigError",
    "EmbeddingProvider",
    "InvalidRequest",
    "LlmError",
    "LLMProvider",
    "LLMResponse",
    "LMStudioProvider",
    "MockProvider",
    "ModelNotFound",
    "NetworkError",
    "NotSupported",
    "OllamaProvider",
    "OpenAIProvider",
    "ProviderError",
    "ProviderFactory",
    "ProviderType",
    "RateLimited",
    "SafetyLimitedEmbeddingProviderWrapper",
    "SafetyLimitedProviderWrapper",
    "SafetyLimitsConfig",
    "SerializationError",
    "StreamOrComplete",
    "stream_with_fallback",
    "TimeoutError",
    "Tokenizer",
    "TokenLimitExceeded",
    "UnknownError",
]
