# edgequake.llm.tokenizer — Token counting (1:1 with Rust tokenizer)

from __future__ import annotations

from typing import Any, List

try:
    import tiktoken
except ImportError:
    tiktoken = None  # type: ignore


def _get_encoding_for_model(model: str):  # type: ignore
    """Return tiktoken encoding for model (cl100k_base fallback for unknown)."""
    if tiktoken is None:
        raise RuntimeError("tiktoken is required for Tokenizer; install tiktoken>=0.7.0")
    model_lower = (model or "").lower()
    # GPT-4o and o1/o3 use o200k when available
    if "gpt-4o" in model_lower or "o1" in model_lower or "o3" in model_lower:
        try:
            return tiktoken.get_encoding("o200k_base")
        except Exception:
            pass
    if "gpt-4" in model_lower or "gpt-3.5" in model_lower or "text-embedding" in model_lower:
        return tiktoken.get_encoding("cl100k_base")
    try:
        return tiktoken.encoding_for_model(model_lower)
    except Exception:
        return tiktoken.get_encoding("cl100k_base")


class Tokenizer:
    """Tokenizer for counting tokens (1:1 with Rust Tokenizer)."""

    def __init__(self, encoding: Any, model: str = "default") -> None:
        self._encoding = encoding
        self._model = model

    @classmethod
    def for_model(cls, model: str) -> "Tokenizer":
        """Create tokenizer for model (fallback cl100k_base for unknown)."""
        enc = _get_encoding_for_model(model)
        return cls(enc, model)

    @classmethod
    def default_tokenizer(cls) -> "Tokenizer":
        """Create default tokenizer (cl100k_base)."""
        if tiktoken is None:
            raise RuntimeError("tiktoken is required for Tokenizer; install tiktoken>=0.7.0")
        return cls(tiktoken.get_encoding("cl100k_base"), "default")

    def count_tokens(self, text: str) -> int:
        """Count tokens in text."""
        return len(self._encoding.encode(text, allowed_special="all"))

    def encode(self, text: str) -> List[int]:
        """Encode text to token IDs."""
        return self._encoding.encode(text, allowed_special="all")

    def decode(self, token_ids: List[int]) -> str:
        """Decode token IDs to text."""
        return self._encoding.decode(token_ids)

    def truncate(self, text: str, max_tokens: int) -> str:
        """Truncate text to fit within max_tokens."""
        tokens = self.encode(text)
        if len(tokens) <= max_tokens:
            return text
        return self.decode(tokens[:max_tokens])

    def chunk(
        self, text: str, max_tokens: int, overlap_tokens: int = 0
    ) -> List[str]:
        """Split text into chunks of at most max_tokens with optional overlap."""
        tokens = self.encode(text)
        chunks: List[str] = []
        start = 0
        while start < len(tokens):
            end = min(start + max_tokens, len(tokens))
            chunks.append(self.decode(tokens[start:end]))
            if end >= len(tokens):
                break
            start = max(0, end - overlap_tokens)
        return chunks

    def model(self) -> str:
        return self._model
