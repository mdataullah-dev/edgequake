# edgequake.query.tokenizer — Token counting for context (1:1 with Rust tokenizer.rs)

from __future__ import annotations


class SimpleTokenizer:
    """Simple tokenizer: ~4 chars per token (1:1 with Rust SimpleTokenizer)."""

    def count_tokens(self, text: str) -> int:
        char_estimate = (len(text) / 4.0)
        word_count = len(text.split())
        return max(int(char_estimate), word_count)


class MockTokenizer:
    """Mock tokenizer with configurable rate (for tests)."""

    def __init__(self, tokens_per_char: float = 0.25):
        self.tokens_per_char = tokens_per_char

    def count_tokens(self, text: str) -> int:
        return max(1, int(len(text) * self.tokens_per_char))
