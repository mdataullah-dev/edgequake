# EdgeQuake Python Backend

1:1 functional replication of the EdgeQuake Rust backend (11 crates, LightRAG algorithm). No new features.

## Status

**STEP 1** (Project setup & architecture proposal) — complete. See [ARCHITECTURE_PROPOSAL_STEP1.md](ARCHITECTURE_PROPOSAL_STEP1.md).

## Prerequisites

- Python 3.11+
- PostgreSQL with pgvector and Apache AGE extensions
- (Optional) Ollama or OpenAI API key for LLM/embeddings

## Install

```bash
cd edgequake_python_backend
pip install -e ".[dev]"
# or
pip install -r requirements.txt
```

## Run (Phase 4 complete — full parity)

Install dependencies (includes `python-multipart` required for PDF upload):

```bash
pip install -e .
# or minimal: pip install fastapi uvicorn python-multipart
```

Start the server (use `--factory` because the app is created by `create_app()`):

```bash
python -m uvicorn edgequake.api.app:create_app --factory --host 0.0.0.0 --port 8080
```

Or: `python -m edgequake` (same host/port).

Verify:

- Health: `curl http://127.0.0.1:8080/health`
- Metrics: `curl http://127.0.0.1:8080/metrics`
- Ollama-style: `curl http://127.0.0.1:8080/api/version` and `curl http://127.0.0.1:8080/api/tags`
- OpenAPI: http://127.0.0.1:8080/docs

**Final run (all phases):**

```bash
cd edgequake_python_backend
pip install -e .
python -m uvicorn edgequake.api.app:create_app --factory --host 0.0.0.0 --port 8080
```

Or: `python -m edgequake` (same host/port). Optional env: `OPENAI_API_KEY`, `OLLAMA_HOST`, `EDGEQUAKE_LLM_PROVIDER`, `EDGEQUAKE_EMBEDDING_PROVIDER`, `JWT_SECRET`. Default storage is in-memory unless `DATABASE_URL` is set.

**Windows:** Double-click `run_server.bat` or in PowerShell from `edgequake_python_backend`: `.\run_server.bat`. Keep the window open while the server runs.

**Server not running?** (1) Run from `edgequake_python_backend`. (2) Install deps: `pip install -e .` (the invalid `unicode-normalization` dependency was removed). (3) If port 8080 is in use (e.g. Errno 10048 on Windows), use another port: `run_server.bat 8081` or `uvicorn ... --port 8081`. (4) Leave the terminal open; the server runs in the foreground until you press Ctrl+C.

Optional env: `OPENAI_API_KEY`, `OLLAMA_HOST`, `EDGEQUAKE_LLM_PROVIDER`, `EDGEQUAKE_EMBEDDING_PROVIDER`. Default storage is in-memory (no `DATABASE_URL` required for minimal run).

**API parity (Phase 4 complete):** The Python server now targets **full parity** with the Rust API:

- **Core RAG:** health, documents, query, graph, pdf, models, workspaces, tasks, lineage
- **Auth & multi-tenant:** auth, users, api-keys, tenants, workspaces
- **Streaming & realtime:** `POST /api/v1/query/stream` (SSE), `POST /api/v1/chat/completions` and `POST /api/v1/chat/completions/stream` (SSE), WebSockets `GET /ws/pipeline/progress`, `GET /ws/progress/{track_id}`
- **Ollama emulation:** `GET /api/version`, `GET /api/tags`, `GET /api/ps`, `POST /api/generate`, `POST /api/chat` (stream and non-stream, NDJSON when `stream=true`)
- **Observability:** `GET /metrics` (Prometheus text format)

See [docs/API_PARITY.md](docs/API_PARITY.md) for the exact list.

## Crate → Module Mapping

| Rust | Python |
|------|--------|
| edgequake-api | `edgequake.api` |
| edgequake-core | `edgequake.core` |
| edgequake-pipeline | `edgequake.pipeline` |
| edgequake-query | `edgequake.query` |
| edgequake-storage | `edgequake.storage` |
| edgequake-llm | `edgequake.llm` |
| edgequake-pdf | `edgequake.pdf` |
| edgequake-auth | `edgequake.auth` |
| edgequake-tasks | `edgequake.tasks` |
| edgequake-rate-limiter | `edgequake.rate_limiter` |
| edgequake-audit | `edgequake.audit` |
