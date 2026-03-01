# edgequake.pipeline.chunker — Text chunking with overlap (1:1 with Rust chunker)

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from typing import Any, List, Optional

from .error import PipelineError

# Result type alias (for type hints only)
Result = type("Result", (), {})


def estimate_tokens(text: str) -> int:
    """Rough approximation: 1 token ≈ 4 chars (1:1 with Rust)."""
    return max(0, (len(text) + 3) // 4)


def _floor_char_boundary(s: str, index: int) -> int:
    """Nearest valid char boundary at or before index (UTF-8 safe)."""
    if index >= len(s):
        return len(s)
    i = index
    while i > 0 and (i >= len(s) or (s[:i] + "x").encode("utf-8")[:-1] != s[:i].encode("utf-8")):
        # In Python, slicing is already by char; we only need to avoid cutting a surrogate
        try:
            s[i - 1]
            break
        except IndexError:
            pass
        i -= 1
    # Simpler: in Python 3, string indexing is by code point; no byte-boundary issue
    return min(index, len(s))


def _ceil_char_boundary(s: str, index: int) -> int:
    if index >= len(s):
        return len(s)
    return min(index, len(s))


def calculate_line_numbers(
    full_text: str, start_offset: int, end_offset: int
) -> tuple[int, int]:
    """Return (start_line, end_line) 1-based (1:1 with Rust)."""
    safe_start = min(start_offset, len(full_text))
    safe_end = min(end_offset, len(full_text))
    before = full_text[:safe_start]
    chunk_text = full_text[safe_start:safe_end]
    start_line = before.count("\n") + 1
    lines_in_chunk = chunk_text.count("\n")
    end_line = start_line + lines_in_chunk
    return (start_line, end_line)


def _find_split_point_internal(
    text: str, target: int, separators: List[str]
) -> int:
    search_start = max(0, target - target // 4)
    search_end = min(target, len(text))
    if search_start >= search_end:
        return min(target, len(text))
    segment = text[search_start:search_end]
    for sep in separators:
        pos = segment.rfind(sep)
        if pos != -1:
            return search_start + pos + len(sep)
    return min(target, len(text))


def _split_text_internal(
    text: str,
    target_size: int,
    overlap: int,
    min_size: int,
    separators: List[str],
) -> List[tuple[str, int, int]]:
    """Return list of (chunk_content, start, end)."""
    if len(text) <= target_size:
        return [(text, 0, len(text))]

    chunks: List[tuple[str, int, int]] = []
    current_pos = 0

    while current_pos < len(text):
        remaining = text[current_pos:]
        if len(remaining) <= target_size:
            chunks.append((remaining, current_pos, len(text)))
            break

        end_pos = min(current_pos + target_size, len(text))
        chunk_text = text[current_pos:end_pos]
        split_point = _find_split_point_internal(chunk_text, target_size, separators)
        actual_end = min(current_pos + split_point, len(text))
        chunk_content = text[current_pos:actual_end]

        if len(chunk_content) >= min_size:
            chunks.append((chunk_content, current_pos, actual_end))

        overlap_pos = max(0, actual_end - overlap)
        current_pos = min(overlap_pos, actual_end)
        if current_pos >= actual_end:
            current_pos = actual_end
    return chunks


@dataclass
class ChunkResult:
    """Result of a chunking operation (1:1 with Rust ChunkResult)."""

    content: str
    tokens: int
    chunk_order_index: int


@dataclass
class ChunkerConfig:
    """Configuration for the chunker (1:1 with Rust ChunkerConfig)."""

    chunk_size: int = 1200
    chunk_overlap: int = 100
    min_chunk_size: int = 100
    separators: List[str] = field(
        default_factory=lambda: [
            "\n\n",
            "\n",
            ". ",
            "! ",
            "? ",
            "; ",
            ", ",
            " ",
        ]
    )
    preserve_sentences: bool = True
    split_by_character: Optional[str] = None
    split_by_character_only: bool = False


@dataclass
class TextChunk:
    """A chunk of text with metadata (1:1 with Rust TextChunk)."""

    id: str
    content: str
    index: int
    start_offset: int
    end_offset: int
    start_line: int = 1
    end_line: int = 1
    token_count: int = 0
    embedding: Optional[List[float]] = None

    @classmethod
    def new(
        cls,
        id: str,
        content: str,
        index: int,
        start_offset: int,
        end_offset: int,
    ) -> "TextChunk":
        return cls(
            id=id,
            content=content,
            index=index,
            start_offset=start_offset,
            end_offset=end_offset,
            start_line=1,
            end_line=1,
            token_count=estimate_tokens(content),
        )

    @classmethod
    def with_line_numbers(
        cls,
        id: str,
        content: str,
        index: int,
        start_offset: int,
        end_offset: int,
        start_line: int,
        end_line: int,
    ) -> "TextChunk":
        return cls(
            id=id,
            content=content,
            index=index,
            start_offset=start_offset,
            end_offset=end_offset,
            start_line=start_line,
            end_line=end_line,
            token_count=estimate_tokens(content),
        )


class TokenBasedChunking:
    """Token-based chunking strategy (1:1 with Rust TokenBasedChunking)."""

    async def chunk(
        self, content: str, config: ChunkerConfig
    ) -> List[ChunkResult]:
        if not content or not content.strip():
            return []

        if config.split_by_character and config.split_by_character_only:
            parts = [
                (s, i)
                for i, s in enumerate(content.split(config.split_by_character))
                if s.strip()
            ]
            return [
                ChunkResult(content=s, tokens=estimate_tokens(s), chunk_order_index=i)
                for s, i in parts
            ]

        target_chars = config.chunk_size * 4
        overlap_chars = config.chunk_overlap * 4
        min_chars = config.min_chunk_size * 4

        chunks = _split_text_internal(
            content, target_chars, overlap_chars, min_chars, config.separators
        )
        return [
            ChunkResult(
                content=text,
                tokens=estimate_tokens(text),
                chunk_order_index=idx,
            )
            for idx, (text, _, _) in enumerate(chunks)
        ]

    def name(self) -> str:
        return "token_based"


def _split_into_sentences(text: str) -> List[str]:
    """Split text into sentences; avoid splitting on Dr., Mr., Inc., etc. (1:1 with Rust)."""
    abbrevs = {
        "Dr.", "Mr.", "Mrs.", "Ms.", "Jr.", "Sr.", "Inc.", "Ltd.", "etc.", "vs.",
        "e.g.", "i.e.", "No.", "St.",
    }
    sentences: List[str] = []
    current: List[str] = []
    for c in text:
        current.append(c)
        if c in ".!?":
            trimmed = "".join(current).strip()
            if len(trimmed) >= 3:
                words = trimmed.split()
                if words and words[-1] not in abbrevs:
                    sentences.append(trimmed)
                    current = []
    if current and "".join(current).strip():
        sentences.append("".join(current).strip())
    return sentences


def _take_overlap_sentences(buffer: List[str], target_tokens: int) -> List[str]:
    """Take sentences from end of buffer to achieve ~target_tokens overlap (1:1 with Rust)."""
    overlap: List[str] = []
    tokens = 0
    for s in reversed(buffer):
        t = estimate_tokens(s)
        if tokens + t > target_tokens and overlap:
            break
        overlap.insert(0, s)
        tokens += t
    return overlap


class CharacterBasedChunking:
    """Character-based chunking (split on one character only). 1:1 with Rust CharacterBasedChunking."""

    def __init__(self, split_character: str = "\n") -> None:
        self.split_character = split_character

    @classmethod
    def by_newline(cls) -> "CharacterBasedChunking":
        return cls("\n")

    @classmethod
    def by_paragraph(cls) -> "CharacterBasedChunking":
        return cls("\n\n")

    async def chunk(self, content: str, config: ChunkerConfig) -> List[ChunkResult]:
        return [
            ChunkResult(content=s, tokens=estimate_tokens(s), chunk_order_index=idx)
            for idx, s in enumerate(content.split(self.split_character))
            if s.strip()
        ]

    def name(self) -> str:
        return "character_based"


class SentenceBoundaryChunking:
    """Chunk on sentence boundaries; overlap by carrying last N sentences (1:1 with Rust)."""

    async def chunk(self, content: str, config: ChunkerConfig) -> List[ChunkResult]:
        if not content or not content.strip():
            return []
        sentences = _split_into_sentences(content)
        if not sentences:
            return await TokenBasedChunking().chunk(content, config)
        target_tokens = config.chunk_size
        overlap_tokens = config.chunk_overlap
        min_tokens = config.min_chunk_size
        chunks_out: List[ChunkResult] = []
        current_chunk: List[str] = []
        current_tokens = 0
        sentence_buffer: List[str] = []
        chunk_index = 0
        for sentence in sentences:
            st = estimate_tokens(sentence)
            if current_tokens + st > target_tokens and current_tokens >= min_tokens:
                chunks_out.append(
                    ChunkResult(
                        content=" ".join(current_chunk).strip(),
                        tokens=current_tokens,
                        chunk_order_index=chunk_index,
                    )
                )
                chunk_index += 1
                overlap_sentences = _take_overlap_sentences(sentence_buffer, overlap_tokens)
                current_chunk = overlap_sentences
                current_tokens = estimate_tokens(" ".join(current_chunk))
                sentence_buffer = []
            if current_chunk:
                current_chunk.append(sentence)
            else:
                current_chunk = [sentence]
            current_tokens += st
            sentence_buffer.append(sentence)
        if current_tokens >= min_tokens:
            chunks_out.append(
                ChunkResult(
                    content=" ".join(current_chunk).strip(),
                    tokens=current_tokens,
                    chunk_order_index=chunk_index,
                )
            )
        return chunks_out

    def name(self) -> str:
        return "sentence_boundary"


def _chunk_paragraphs(paragraphs: List[str], config: ChunkerConfig) -> List[ChunkResult]:
    """Helper: chunk paragraph list into size-limited chunks (1:1 with Rust chunk_paragraphs)."""
    target_tokens = config.chunk_size
    min_tokens = config.min_chunk_size
    chunks_out: List[ChunkResult] = []
    current_chunk: List[str] = []
    current_tokens = 0
    chunk_index = 0
    for para in paragraphs:
        pt = estimate_tokens(para)
        if pt >= target_tokens:
            if current_tokens >= min_tokens:
                chunks_out.append(
                    ChunkResult(
                        content="\n\n".join(current_chunk).strip(),
                        tokens=current_tokens,
                        chunk_order_index=chunk_index,
                    )
                )
                chunk_index += 1
                current_chunk = []
                current_tokens = 0
            chunks_out.append(
                ChunkResult(content=para, tokens=pt, chunk_order_index=chunk_index)
            )
            chunk_index += 1
            continue
        if current_tokens + pt > target_tokens and current_tokens >= min_tokens:
            chunks_out.append(
                ChunkResult(
                    content="\n\n".join(current_chunk).strip(),
                    tokens=current_tokens,
                    chunk_order_index=chunk_index,
                )
            )
            chunk_index += 1
            current_chunk = []
            current_tokens = 0
        if current_chunk:
            current_chunk.append(para)
        else:
            current_chunk = [para]
        current_tokens += pt
    if current_tokens >= min_tokens:
        chunks_out.append(
            ChunkResult(
                content="\n\n".join(current_chunk).strip(),
                tokens=current_tokens,
                chunk_order_index=chunk_index,
            )
        )
    return chunks_out


class ParagraphBoundaryChunking:
    """Chunk on paragraph boundaries (double newline); fallback single newline (1:1 with Rust)."""

    async def chunk(self, content: str, config: ChunkerConfig) -> List[ChunkResult]:
        if not content or not content.strip():
            return []
        paragraphs = [s for s in content.split("\n\n") if s.strip()]
        if not paragraphs:
            single = [s for s in content.split("\n") if s.strip()]
            if not single:
                return await TokenBasedChunking().chunk(content, config)
            return _chunk_paragraphs(single, config)
        return _chunk_paragraphs(paragraphs, config)

    def name(self) -> str:
        return "paragraph_boundary"


class Chunker:
    """Text chunker (1:1 with Rust Chunker)."""

    def __init__(
        self,
        config: Optional[ChunkerConfig] = None,
        strategy: Optional[Any] = None,
    ):
        self.config = config or ChunkerConfig()
        self._strategy = strategy or TokenBasedChunking()

    @classmethod
    def default_chunker(cls) -> "Chunker":
        return cls(ChunkerConfig())

    @classmethod
    def with_strategy(cls, config: ChunkerConfig, strategy: Any) -> "Chunker":
        return cls(config=config, strategy=strategy)

    @classmethod
    def character_chunker(cls, split_character: str) -> "Chunker":
        config = ChunkerConfig(
            split_by_character=split_character,
            split_by_character_only=True,
        )
        return cls(config=config, strategy=CharacterBasedChunking(split_character))

    async def chunk_async(self, text: str, doc_id: str) -> List[TextChunk]:
        import asyncio

        results = await self._strategy.chunk(text, self.config)
        cumulative_offset = 0
        out: List[TextChunk] = []
        for r in results:
            chunk_id = f"{doc_id}-chunk-{r.chunk_order_index}"
            start_offset = cumulative_offset
            end_offset = cumulative_offset + len(r.content)
            start_line, end_line = calculate_line_numbers(text, start_offset, end_offset)
            cumulative_offset = end_offset
            out.append(
                TextChunk.with_line_numbers(
                    chunk_id,
                    r.content,
                    r.chunk_order_index,
                    start_offset,
                    end_offset,
                    start_line,
                    end_line,
                )
            )
        return out

    def chunk(self, text: str, doc_id: str) -> List[TextChunk]:
        """Synchronous chunk (1:1 with Rust chunk()). Uses asyncio.run when not in loop."""
        try:
            asyncio.get_running_loop()
        except RuntimeError:
            return asyncio.run(self.chunk_async(text, doc_id))
        # Already in async context: must be called with await from caller
        raise RuntimeError(
            "Chunker.chunk() is sync; from async code use await chunker.chunk_async(text, doc_id)"
        )

    def strategy_name(self) -> str:
        return self._strategy.name()
