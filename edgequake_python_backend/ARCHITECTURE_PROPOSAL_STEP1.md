# EdgeQuake Python Backend — STEP 1: Project Setup & Architecture Proposal

This document is the **STEP 1** deliverable for the 1:1 migration of the EdgeQuake Rust backend (11 crates, ~58k lines) to a modular, production-grade asynchronous Python backend. No new features; functional replication only.

---

## 1. Rust → Python Crate Mapping (Recap)

| Rust Crate | Python Package / Module | Notes |
|------------|-------------------------|--------|
| `edgequake-api` (Axum) | FastAPI app + `api/` | REST, OpenAPI, handlers |
| `edgequake-core` | `core/` | Orchestration, config, EdgeQuake facade |
| `edgequake-pipeline` | `pipeline/` | Chunking, extraction, embedding, lineage |
| `edgequake-query` | `query/` | Naive, Local, Global, Hybrid, Mix strategies |
| `edgequake-storage` | `storage/` | KV, Vector (pgvector), Graph (AGE), PDF metadata |
| `edgequake-llm` | `llm/` | OpenAI, Ollama, Mock; embeddings; traits |
| `edgequake-pdf` | `pdf/` | PDF → Markdown extraction (no new features) |
| `edgequake-auth` | `auth/` | JWT, API key, RBAC, FastAPI dependencies |
| `edgequake-tasks` | `tasks/` | Background tasks (FastAPI BackgroundTasks or Celery) |
| `edgequake-rate-limiter` | `rate_limiter/` | Token-bucket middleware |
| `edgequake-audit` | `audit/` | Audit events, logging, optional DB sink |

---

## 2. Proposed Directory Tree

```
edgequake_python_backend/
├── pyproject.toml
├── requirements.txt
├── requirements-dev.txt
├── .env.example
├── README.md
│
├── edgequake/                      # Top-level package (single installable)
│   ├── __init__.py
│   ├── __main__.py                 # python -m edgequake
│   │
│   ├── api/                        # edgequake-api → FastAPI
│   │   ├── __init__.py
│   │   ├── app.py                  # FastAPI app factory, lifespan
│   │   ├── routes/
│   │   │   ├── __init__.py
│   │   │   ├── health.py
│   │   │   ├── documents.py
│   │   │   ├── query.py
│   │   │   ├── chat.py
│   │   │   ├── graph.py
│   │   │   ├── workspaces.py
│   │   │   ├── tasks.py
│   │   │   ├── conversations.py
│   │   │   ├── entities.py
│   │   │   ├── relationships.py
│   │   │   ├── lineage.py
│   │   │   ├── metrics.py
│   │   │   ├── ollama.py
│   │   │   ├── auth.py
│   │   │   ├── models.py
│   │   │   ├── pdf_upload.py
│   │   │   ├── pipeline.py
│   │   │   ├── settings.py
│   │   │   ├── costs.py
│   │   │   └── websocket.py
│   │   ├── middleware/
│   │   │   ├── __init__.py
│   │   │   ├── auth.py
│   │   │   ├── rate_limit.py
│   │   │   └── tenant.py
│   │   ├── dependencies.py
│   │   ├── state.py
│   │   ├── validation.py
│   │   └── openapi.py
│   │
│   ├── core/                       # edgequake-core
│   │   ├── __init__.py
│   │   ├── config.py
│   │   ├── types.py                # Document, Chunk, GraphEntity, etc.
│   │   ├── error.py
│   │   ├── orchestrator.py         # EdgeQuake, Orchestrator
│   │   ├── query.py                # QueryEngine binding
│   │   ├── workspace_service.py
│   │   ├── conversation_service.py
│   │   ├── tenant_manager.py
│   │   ├── token_budget.py
│   │   ├── keyword_extractor.py
│   │   ├── cache.py
│   │   ├── utils.py
│   │   └── impl/                   # Postgres-backed service impls
│   │       ├── __init__.py
│   │       ├── conversation_service_impl.py
│   │       └── workspace_service_impl.py
│   │
│   ├── pipeline/                   # edgequake-pipeline
│   │   ├── __init__.py
│   │   ├── pipeline.py             # DocumentPipeline
│   │   ├── chunker.py
│   │   ├── extractor.py            # Entity/relationship extraction
│   │   ├── merger.py
│   │   ├── summarizer.py
│   │   ├── sanitizer.py
│   │   ├── validation.py
│   │   ├── lineage.py
│   │   ├── progress.py
│   │   ├── cache.py
│   │   ├── ingestion_types.py
│   │   ├── error.py
│   │   └── prompts/
│   │       ├── __init__.py
│   │       ├── entity_extraction.py
│   │       ├── normalizer.py
│   │       ├── parser.py
│   │       └── summarization.py
│   │
│   ├── query/                      # edgequake-query
│   │   ├── __init__.py
│   │   ├── engine.py               # SOTAQueryEngine / QueryEngine
│   │   ├── modes.py                # QueryMode (Naive, Local, Global, Hybrid, Mix)
│   │   ├── strategies.py           # NaiveStrategy, LocalStrategy, etc.
│   │   ├── context.py              # QueryContext
│   │   ├── chunk_retrieval.py
│   │   ├── vector_filter.py
│   │   ├── truncation.py
│   │   ├── helpers.py
│   │   ├── keywords.py             # LLM keyword extraction
│   │   ├── sota_engine.py
│   │   └── error.py
│   │
│   ├── storage/                    # edgequake-storage
│   │   ├── __init__.py
│   │   ├── traits.py               # Protocols: KVStorage, VectorStorage, GraphStorage
│   │   ├── error.py
│   │   ├── community.py            # Community detection
│   │   ├── pdf_storage.py          # PdfDocumentStorage, PDF metadata
│   │   ├── adapters/
│   │   │   ├── __init__.py
│   │   │   ├── memory/
│   │   │   │   ├── __init__.py
│   │   │   │   ├── kv.py
│   │   │   │   ├── vector.py
│   │   │   │   ├── graph.py
│   │   │   │   └── workspace_vector.py
│   │   │   └── postgres/
│   │   │       ├── __init__.py
│   │   │       ├── config.py
│   │   │       ├── connection.py
│   │   │       ├── kv.py
│   │   │       ├── vector.py       # pgvector
│   │   │       ├── graph.py        # Apache AGE (Cypher via SQL)
│   │   │       ├── conversation.py
│   │   │       ├── workspace_vector.py
│   │   │       ├── pdf_storage_impl.py
│   │   │       ├── pdf_list_query.py
│   │   │       └── rls.py
│   │   └── types.py                # GraphNode, GraphEdge, VectorSearchResult
│   │
│   ├── llm/                        # edgequake-llm
│   │   ├── __init__.py
│   │   ├── traits.py               # LLMProvider, EmbeddingProvider, ChatMessage, etc.
│   │   ├── error.py
│   │   ├── factory.py              # ProviderFactory
│   │   ├── model_config.py
│   │   ├── tokenizer.py
│   │   ├── rate_limiter.py
│   │   ├── safety_limits.py
│   │   ├── cache.py
│   │   ├── reranker.py
│   │   └── providers/
│   │       ├── __init__.py
│   │       ├── openai_.py
│   │       ├── ollama.py
│   │       ├── mock_.py
│   │       ├── azure_openai.py
│   │       ├── lmstudio.py
│   │       ├── gemini.py
│   │       └── jina.py
│   │
│   ├── pdf/                        # edgequake-pdf
│   │   ├── __init__.py
│   │   ├── config.py
│   │   ├── error.py
│   │   ├── extractor.py            # PdfExtractor, extract_to_markdown
│   │   ├── progress.py
│   │   ├── backend/                # PDFium or pypdfium2 / pdf2image
│   │   │   ├── __init__.py
│   │   │   └── pdfium.py
│   │   ├── layout/
│   │   │   ├── __init__.py
│   │   │   └── reading_order.py
│   │   ├── pipeline/
│   │   │   ├── __init__.py
│   │   │   └── processors.py
│   │   ├── processors/
│   │   │   ├── __init__.py
│   │   │   ├── text.py
│   │   │   ├── table.py
│   │   │   └── style.py
│   │   ├── renderers/
│   │   │   ├── __init__.py
│   │   │   └── markdown.py
│   │   ├── formula/
│   │   │   ├── __init__.py
│   │   │   └── latex.py
│   │   ├── image_ocr.py
│   │   ├── rendering.py
│   │   └── schema.py               # Block-based doc representation
│   │
│   ├── auth/                       # edgequake-auth
│   │   ├── __init__.py
│   │   ├── config.py
│   │   ├── error.py
│   │   ├── jwt.py
│   │   ├── password.py             # Argon2
│   │   ├── rbac.py
│   │   ├── tenant.py
│   │   ├── types.py
│   │   └── extractors.py           # FastAPI dependency injection
│   │
│   ├── tasks/                      # edgequake-tasks
│   │   ├── __init__.py
│   │   ├── types.py
│   │   ├── error.py
│   │   ├── queue.py
│   │   ├── storage.py
│   │   ├── worker.py
│   │   ├── progress.py
│   │   ├── pipeline_state.py
│   │   ├── memory.py
│   │   └── postgres.py
│   │
│   ├── rate_limiter/               # edgequake-rate-limiter
│   │   ├── __init__.py
│   │   ├── config.py
│   │   ├── limiter.py              # Token bucket
│   │   └── middleware.py
│   │
│   └── audit/                      # edgequake-audit
│       ├── __init__.py
│       ├── event.py
│       └── logger.py
│
├── tests/
│   ├── __init__.py
│   ├── conftest.py
│   ├── unit/
│   │   ├── test_llm.py
│   │   ├── test_storage.py
│   │   ├── test_pipeline.py
│   │   └── ...
│   └── integration/
│       ├── test_api.py
│       └── test_postgres.py
│
└── scripts/
    ├── run_server.py
    └── migrate_db.py
```

---

## 3. Dependency Strategy

- **Primary**: `pyproject.toml` (PEP 621) for install and dev tooling.
- **Optional**: `requirements.txt` generated from `pyproject.toml` for CI/docker or lockfile use.

---

## 4. Rationale for Key Libraries

| Concern | Rust | Python choice |
|--------|------|----------------|
| HTTP server | Axum | **FastAPI** (async, OpenAPI, dependency injection) |
| Serialization / validation | serde | **Pydantic** (v2) |
| PostgreSQL + pgvector | sqlx | **asyncpg** + **pgvector** (or raw SQL for vectors) |
| Apache AGE | Custom AGE/sqlx | **asyncpg** + raw SQL calling AGE Cypher (LOAD age; SELECT * FROM cypher(...)) |
| LLM | async-openai, reqwest | **openai** (async), **httpx** (Ollama / custom) |
| Background jobs | tokio + channels / Redis | **FastAPI BackgroundTasks** first; **Celery** optional |
| Auth | Argon2, jsonwebtoken | **argon2-cffi**, **PyJWT** |
| Rate limiting | Token bucket (DashMap) | **Token bucket** in-memory; optional **slowapi** |
| Logging / audit | tracing | **structlog** or **loguru** |
| PDF extraction | pdfium-render | **pypdfium2** or **pdf2image** + text extraction (1:1 algo, no new features) |

---

## 5. Next Step

Once you approve this structure and dependency set, **STEP 2** will implement the foundational modules: **llm** and **storage** (traits + memory + postgres/pgvector/AGE) in Python under `edgequake_python_backend/`.
