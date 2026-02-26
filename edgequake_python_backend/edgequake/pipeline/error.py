# edgequake.pipeline.error — Pipeline and chunk-level errors (1:1 with Rust)

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Union


class PipelineError(Exception):
    """Pipeline error (1:1 with Rust PipelineError)."""

    pass


@dataclass
class ChunkFailure:
    """Details of a failed chunk extraction (1:1 with Rust ChunkFailure)."""

    chunk_index: int
    chunk_id: str
    error: str
    retry_attempts: int
    was_timeout: bool
    processing_time_ms: int


# ChunkExtractionOutcome: Union[tuple[int, ExtractionResult], ChunkFailure]
# Success = (chunk_index, ExtractionResult), Failed = ChunkFailure


@dataclass
class ResilientExtractionResult:
    """Result of resilient parallel extraction (1:1 with Rust)."""

    successful_extractions: List["ExtractionResult"] = field(default_factory=list)
    failed_chunks: List[ChunkFailure] = field(default_factory=list)
    total_chunks: int = 0
    success_rate: float = 0.0

    @classmethod
    def from_outcomes(
        cls,
        outcomes: List[Union[tuple[int, "ExtractionResult"], ChunkFailure]],
    ) -> "ResilientExtractionResult":
        from .extractor import ExtractionResult

        successes: List[ExtractionResult] = []
        failures: List[ChunkFailure] = []
        for o in outcomes:
            if isinstance(o, ChunkFailure):
                failures.append(o)
            else:
                _idx, result = o
                successes.append(result)
        # Sort successes by chunk order
        def chunk_order_key(r: ExtractionResult) -> int:
            try:
                parts = r.source_chunk_id.rsplit("_", 1)
                if len(parts) == 2:
                    return int(parts[1])
            except (ValueError, IndexError):
                pass
            return 0

        successes.sort(key=chunk_order_key)
        total = len(successes) + len(failures)
        rate = (len(successes) / total) if total else 0.0
        return cls(
            successful_extractions=successes,
            failed_chunks=failures,
            total_chunks=total,
            success_rate=rate,
        )
