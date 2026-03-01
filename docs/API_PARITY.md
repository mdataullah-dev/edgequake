# EdgeQuake API Parity: Rust (Axum) vs Python (FastAPI)

This document records the **100% endpoint parity** achieved between the original Rust backend (`edgequake/crates/edgequake-api`) and the Python FastAPI backend (`edgequake_python_backend`).

## Audit Summary (Post-Phase 4 + Parity Audit)

- **Endpoint parity**: Every route in Rust `routes.rs` has a matching path and HTTP method in Python.
- **Path parameters**: Aligned (e.g. `track_id` for tasks, `document_id`, `workspace_id`, `entity_name`, etc.).
- **Query parameters**: Accepted where Rust defines them (e.g. list_tasks: tenant_id, workspace_id, status, task_type, page, page_size, sort, order).
- **Request/response schemas**: Task responses use `track_id` and Rust-shaped TaskResponse (tenant_id, workspace_id, task_type, status, created_at, etc.). Health, ready, live match.
- **Realtime**: WebSockets (`/ws/pipeline/progress`, `/ws/progress/{track_id}`), GET `/metrics`, SSE for query/stream and chat/completions/stream, Ollama NDJSON streaming.
- **Middleware**: Audit logging, rate limiting (120/min, burst 20). Auth: JWT + optional auth context; X-Tenant-ID, X-Workspace-ID supported.

## Route Inventory (Python)

| Area | Paths |
|------|--------|
| **Root** | GET /health, /ready, /live, /metrics |
| **WebSocket** | GET /ws/pipeline/progress, /ws/progress/{track_id} |
| **Ollama** | GET /api/version, /api/tags, /api/ps; POST /api/generate, /api/chat |
| **Auth** | POST /api/v1/auth/login, refresh, logout; GET /api/v1/auth/me |
| **Users** | POST, GET /api/v1/users; GET, DELETE /api/v1/users/{user_id} |
| **API Keys** | POST, GET /api/v1/api-keys; DELETE /api/v1/api-keys/{key_id} |
| **Tenants** | POST, GET /api/v1/tenants; GET, PUT, DELETE /api/v1/tenants/{tenant_id} |
| **Workspaces** | POST, GET /api/v1/tenants/{tenant_id}/workspaces; GET by-slug/{slug}; GET, PUT, DELETE /api/v1/workspaces/{workspace_id}; GET stats, metrics-history; POST metrics-snapshot, rebuild-embeddings, rebuild-knowledge-graph, reprocess-documents |
| **Documents** | POST, GET, DELETE /api/v1/documents; GET track/{track_id}; POST upload, upload/batch, scan, reprocess, recover-stuck; GET/POST/DELETE document by id; deletion-impact, retry-chunks, failed-chunks |
| **PDF** | POST, GET /api/v1/documents/pdf; GET progress/{track_id}; GET/DELETE /api/v1/documents/pdf/{pdf_id}; retry, cancel, download, content |
| **Query** | POST /api/v1/query, /api/v1/query/stream |
| **Chat** | POST /api/v1/chat/completions, /api/v1/chat/completions/stream |
| **Conversations** | GET, POST /api/v1/conversations; import; bulk delete/archive/move; GET, PATCH, DELETE /api/v1/conversations/{id}; messages, share |
| **Messages** | PATCH, DELETE /api/v1/messages/{message_id} |
| **Folders** | GET, POST /api/v1/folders; PATCH, DELETE /api/v1/folders/{folder_id} |
| **Shared** | GET /api/v1/shared/{share_id} |
| **Graph** | GET /api/v1/graph, /graph/stats, /graph/stream; nodes, labels, degrees/batch; entities CRUD + exists, merge, neighborhood; relationships CRUD |
| **Tasks** | GET /api/v1/tasks, /api/v1/tasks/{track_id}; POST cancel, retry (path param: track_id) |
| **Pipeline** | GET /api/v1/pipeline/status, queue-metrics; POST cancel; GET costs/pricing; POST costs/estimate |
| **Costs** | GET /api/v1/costs/summary, history, budget; PATCH budget |
| **Lineage** | GET /api/v1/lineage/entities/{entity_name}, /lineage/documents/{document_id} |
| **Chunks** | GET /api/v1/chunks/{chunk_id} |
| **Provenance** | GET /api/v1/entities/{entity_id}/provenance |
| **Settings** | GET /api/v1/settings/provider/status, /settings/providers |
| **Models** | GET /api/v1/models, /models/llm, /models/embedding, /models/health, /models/{provider}, /models/{provider}/{model} |

## Schema Parity Notes

- **Tasks**: Response uses `track_id` (not task_id); list response includes `pagination` and `statistics` (pending, processing, indexed, failed, cancelled).
- **Health**: JSON with status, version, storage_mode, workspace_id, components, optional llm_provider_name, providers, schema, pdf_storage_enabled.
- **Ready/Live**: Plain text `OK` (PlainTextResponse).

## Verification

Run the Python app and open `/docs` to confirm all routes. Total route count (including OpenAPI UI): 136+.
