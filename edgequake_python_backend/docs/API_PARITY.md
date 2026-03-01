# Python API vs Rust API parity

The Python FastAPI server implements a **core subset** of the Rust Axum API. For the routes listed below, **paths, HTTP methods, and response shapes** are aligned with the Rust implementation.

## Exact same (paths + behavior)

| Method | Path | Python | Rust | Notes |
|--------|------|--------|------|-------|
| GET | `/health` | ✅ | ✅ | Same JSON: `status`, `version`, `storage_mode`, `workspace_id`, `components`, `llm_provider_name`, `providers` |
| GET | `/ready` | ✅ | ✅ | Returns `"OK"` |
| GET | `/live` | ✅ | ✅ | Returns `"OK"` |
| POST | `/api/v1/documents` | ✅ | ✅ | JSON body: `content`, optional `title`, `async_processing`. Returns `document_id`, `status`, `track_id`, `task_id?`, counts |
| GET | `/api/v1/documents` | ✅ | ✅ | Returns `{ "documents": [...] }` |
| GET | `/api/v1/documents/{document_id}` | ✅ | ✅ | 404 if not found |
| DELETE | `/api/v1/documents/{document_id}` | ✅ | ✅ | Cascade delete chunks/entities |
| POST | `/api/v1/query` | ✅ | ✅ | Body: `query`, optional `mode`, `context_only`. Returns `answer`, `mode`, `sources`, `stats` |
| GET | `/api/v1/graph` | ✅ | ✅ | Query params: `start_node?`, `depth?`, `max_nodes?`. Returns nodes/edges |
| GET | `/api/v1/graph/stats` | ✅ | ✅ | Returns `node_count`, `edge_count` |
| POST | `/api/v1/documents/pdf` | ✅ | ✅ | Multipart file upload |
| GET | `/api/v1/documents/pdf` | ✅ | ✅ | List PDFs |
| GET | `/api/v1/documents/pdf/{pdf_id}` | ✅ | ✅ | Get one PDF metadata |
| DELETE | `/api/v1/documents/pdf/{pdf_id}` | ✅ | ✅ | Delete PDF |
| GET | `/api/v1/models` | ✅ | ✅ | List models / provider info |
| GET | `/api/v1/models/llm` | ✅ | ✅ | LLM provider + model |
| GET | `/api/v1/models/embedding` | ✅ | ✅ | Embedding provider + model + dimension |
| GET | `/api/v1/workspaces` | ✅ | ✅ | Returns default workspace list |
| GET | `/api/v1/tasks/{task_id}` | ✅ | ✅ | Task status by id |
| GET | `/api/v1/tasks` | ✅ | ✅ | List tasks (Python: in-memory list) |

## Not implemented in Python (Rust-only)

These exist in the Rust API but are **not** ported to Python. Using them would require new routes and backing logic.

- **Root:** `/metrics`, `/ws/pipeline/progress`, `/ws/progress/{track_id}`
- **Ollama emulation:** `/api/version`, `/api/tags`, `/api/ps`, `/api/generate`, `/api/chat`
- **Auth:** `/api/v1/auth/login`, `refresh`, `logout`, `/api/v1/auth/me`
- **Users:** `/api/v1/users` (POST, GET), `/api/v1/users/{user_id}` (GET, DELETE)
- **API keys:** `/api/v1/api-keys` (POST, GET), `/api/v1/api-keys/{key_id}` (DELETE)
- **Tenants:** full CRUD under `/api/v1/tenants`
- **Workspaces:** create, update, delete, stats, rebuild embeddings/KG, reprocess, metrics history, etc.
- **Documents (extra):** `DELETE /documents` (delete all), track status, `/documents/upload`, batch upload, PDF progress/retry/cancel/download/content, scan, reprocess, recover-stuck, analyze deletion, retry failed chunks, list failed chunks
- **Query:** `/api/v1/query/stream`
- **Chat:** `/api/v1/chat/completions`, `/api/v1/chat/completions/stream`
- **Conversations / folders / shared:** all conversation and folder endpoints
- **Graph (extra):** stream, `/graph/nodes/{node_id}`, search nodes/labels, popular labels, degrees batch, entities CRUD, relationships CRUD, entity neighborhood, lineage
- **Tasks (extra):** `POST /tasks/{track_id}/cancel`, `POST /tasks/{track_id}/retry`
- **Pipeline:** status, cancel, queue-metrics, pricing, cost estimate
- **Costs:** summary, history, budget (GET/PATCH)
- **Lineage / chunks / provenance:** entity lineage, document lineage, chunk detail, entity provenance
- **Providers:** status, list providers, `/models/{provider}`, `/models/{provider}/{model}`, `/models/health`

## Summary

- **Same:** Health, core documents (insert/list/get/delete), query (non-streaming), graph (get + stats), documents/pdf (upload/list/get/delete), models (list/llm/embedding), workspaces (list), tasks (get/list). Request/response shapes match for these.
- **Not same:** Everything else in the Rust API (auth, users, tenants, streaming, chat, conversations, full graph CRUD, pipeline, costs, providers, etc.) is Rust-only unless we add it to Python.

So: the Python server is **not** the full Rust API; it is a **1:1 match for the core RAG endpoints** above, with the same route paths and response behavior.
