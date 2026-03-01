# Application state (1:1 with Rust state.rs)

from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Any, Optional

from edgequake.core import EdgeQuake, EdgeQuakeConfig
from edgequake.llm.factory import ProviderFactory
from edgequake.storage.adapters.memory import MemoryKVStorage, MemoryVectorStorage, MemoryGraphStorage
from edgequake.tasks import ChannelTaskQueue, MemoryTaskStorage, OrchestratorTaskProcessor, WorkerPool, WorkerPoolConfig


@dataclass
class AppState:
    """State attached to FastAPI app (1:1 with Rust AppState)."""

    kv_storage: Any
    vector_storage: Any
    graph_storage: Any
    llm_provider: Any
    embedding_provider: Any
    orchestrator: EdgeQuake
    task_storage: Optional[MemoryTaskStorage] = None
    task_queue: Optional[ChannelTaskQueue] = None
    worker_pool: Optional[WorkerPool] = None
    storage_mode: str = "memory"
    workspace_id: str = "default"
    pdf_extractor: Optional[Any] = None


async def create_app_state(
    *,
    storage_mode: str = "memory",
    workspace_id: str = "default",
    use_task_queue: bool = True,
) -> AppState:
    """Build app state with memory storage and LLM/embedding from env (1:1 with Rust)."""
    kv = MemoryKVStorage("default")
    try:
        llm, emb = ProviderFactory.from_env()
    except Exception:
        from edgequake.llm.providers.mock_ import MockProvider
        llm = MockProvider()
        emb = MockProvider(dimension=384)
    dim = emb.dimension()
    vector = MemoryVectorStorage("default", dim)
    graph = MemoryGraphStorage("default")

    await kv.initialize()
    await vector.initialize()
    await graph.initialize()

    config = EdgeQuakeConfig(
        namespace="default",
        workspace_id=workspace_id,
        chunk_token_size=1200,
        chunk_overlap_token_size=100,
    )
    orchestrator = EdgeQuake(
        config,
        kv_storage=kv,
        vector_storage=vector,
        graph_storage=graph,
        llm_provider=llm,
        embedding_provider=emb,
    )

    task_storage = None
    task_queue = None
    worker_pool = None
    if use_task_queue:
        task_storage = MemoryTaskStorage()
        task_queue = ChannelTaskQueue(capacity=100)
        processor = OrchestratorTaskProcessor(orchestrator)
        pool_config = WorkerPoolConfig(num_workers=2, auto_retry=True)
        worker_pool = WorkerPool(pool_config, task_queue, task_storage, processor)

    pdf_extractor = None
    try:
        from edgequake.pdf import PdfExtractor
        pdf_extractor = PdfExtractor()
    except Exception:
        pass

    return AppState(
        kv_storage=kv,
        vector_storage=vector,
        graph_storage=graph,
        llm_provider=llm,
        embedding_provider=emb,
        orchestrator=orchestrator,
        task_storage=task_storage,
        task_queue=task_queue,
        worker_pool=worker_pool,
        storage_mode=storage_mode,
        workspace_id=workspace_id,
        pdf_extractor=pdf_extractor,
    )
