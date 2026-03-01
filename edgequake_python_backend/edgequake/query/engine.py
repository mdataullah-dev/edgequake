# edgequake.query.engine — Query engine (1:1 with Rust engine.rs)

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from .context import QueryContext
from .modes import QueryMode
from .strategies import StrategyConfig, create_strategy, QueryStrategy
from .truncation import TruncationConfig, balance_context
from .tokenizer import SimpleTokenizer


@dataclass
class QueryStats:
    """Timing and token stats (1:1 with Rust QueryStats)."""

    embedding_time_ms: float = 0.0
    retrieval_time_ms: float = 0.0
    generation_time_ms: float = 0.0
    total_time_ms: float = 0.0
    context_tokens: int = 0
    generated_tokens: int = 0


@dataclass
class QueryEngineConfig:
    """Configuration for the query engine (1:1 with Rust QueryEngineConfig)."""

    default_mode: QueryMode = QueryMode.HYBRID
    max_chunks: int = 20
    max_entities: int = 60
    max_context_tokens: int = 30000
    graph_depth: int = 2
    min_score: float = 0.1
    include_sources: bool = True
    use_keyword_extraction: bool = False
    truncation: TruncationConfig = field(default_factory=TruncationConfig)


@dataclass
class ConversationMessage:
    """A single message in conversation history (1:1 with Rust ConversationMessage)."""

    role: str
    content: str


@dataclass
class QueryRequest:
    """A query request (1:1 with Rust QueryRequest)."""

    query: str
    mode: Optional[QueryMode] = None
    max_results: Optional[int] = None
    context_only: bool = False
    prompt_only: bool = False
    params: Dict[str, Any] = field(default_factory=dict)
    conversation_history: List[ConversationMessage] = field(default_factory=list)
    enable_rerank: bool = False
    rerank_top_k: int = 20
    llm_provider: Optional[str] = None
    llm_model: Optional[str] = None
    tenant_id: Optional[str] = None
    workspace_id: Optional[str] = None

    def with_llm_provider(self, provider: str) -> "QueryRequest":
        self.llm_provider = provider
        return self

    def with_llm_model(self, model: str) -> "QueryRequest":
        self.llm_model = model
        return self

    def with_llm_full_id(self, provider: str, model: str) -> "QueryRequest":
        self.llm_provider = provider
        self.llm_model = model
        return self

    def with_tenant_id(self, tenant_id: str) -> "QueryRequest":
        self.tenant_id = tenant_id
        return self

    def with_workspace_id(self, workspace_id: str) -> "QueryRequest":
        self.workspace_id = workspace_id
        return self

    def with_rerank(self, enable: bool = True, top_k: int = 20) -> "QueryRequest":
        self.enable_rerank = enable
        self.rerank_top_k = top_k
        return self

    def with_rerank_top_k(self, top_k: int) -> "QueryRequest":
        self.rerank_top_k = top_k
        return self


@dataclass
class QueryResponse:
    """Response from the query engine (1:1 with Rust QueryResponse)."""

    answer: str
    context: QueryContext
    mode: QueryMode
    stats: QueryStats = field(default_factory=QueryStats)
    sources: List[Any] = field(default_factory=list)
    model: Optional[str] = None
    prompt_tokens: int = 0
    completion_tokens: int = 0


class QueryEngine:
    """Query engine: embed -> strategy -> truncate -> optional LLM (1:1 with Rust QueryEngine)."""

    def __init__(
        self,
        config: QueryEngineConfig,
        *,
        vector_storage: Any,
        graph_storage: Any,
        embedding_provider: Any,
        llm_provider: Optional[Any] = None,
    ):
        self.config = config
        self._vector_storage = vector_storage
        self._graph_storage = graph_storage
        self._embedding_provider = embedding_provider
        self._llm_provider = llm_provider
        self._tokenizer = SimpleTokenizer()

    async def execute(self, request: QueryRequest) -> QueryResponse:
        total_start = time.perf_counter()
        stats = QueryStats()

        mode = request.mode or self.config.default_mode
        strategy = create_strategy(mode, self._vector_storage, self._graph_storage)
        strategy_config = StrategyConfig(
            max_chunks=self.config.max_chunks,
            max_entities=self.config.max_entities,
            min_score=self.config.min_score,
        )

        t0 = time.perf_counter()
        query_embedding = await self._embedding_provider.embed_one(request.query)
        stats.embedding_time_ms = (time.perf_counter() - t0) * 1000.0

        t1 = time.perf_counter()
        context = await strategy.execute(
            request.query, query_embedding, strategy_config
        )
        context = balance_context(context, self.config.truncation, self._tokenizer)
        stats.retrieval_time_ms = (time.perf_counter() - t1) * 1000.0
        stats.context_tokens = context.token_count

        if request.context_only:
            stats.total_time_ms = (time.perf_counter() - total_start) * 1000.0
            return QueryResponse(answer="", context=context, mode=mode, stats=stats)

        answer = ""
        if request.prompt_only:
            prompt = self._build_prompt(request, context)
            stats.total_time_ms = (time.perf_counter() - total_start) * 1000.0
            return QueryResponse(
                answer=prompt,
                context=context,
                mode=mode,
                stats=stats,
            )

        if self._llm_provider:
            prompt = self._build_prompt(request, context)
            t2 = time.perf_counter()
            resp = await self._llm_provider.complete(prompt)
            stats.generation_time_ms = (time.perf_counter() - t2) * 1000.0
            answer = getattr(resp, "content", str(resp))
            stats.generated_tokens = getattr(resp, "completion_tokens", 0) or 0

        stats.total_time_ms = (time.perf_counter() - total_start) * 1000.0
        return QueryResponse(
            answer=answer,
            context=context,
            mode=mode,
            stats=stats,
            model=getattr(self._llm_provider, "model", None) if self._llm_provider else None,
        )

    def _build_prompt(self, request: QueryRequest, context: QueryContext) -> str:
        """Prompt text 1:1 with Rust: Context / Question / Answer sections."""
        context_text = context.to_context_string()
        return (
            "You are a helpful assistant. Answer the user's question based on the following context.\n\n"
            "## Context\n"
            f"{context_text}\n\n"
            "## Question\n"
            f"{request.query}\n\n"
            "## Answer\n"
            "Provide a clear, accurate answer based on the context above. "
            "If the context doesn't contain enough information to answer the question, say so."
        )
