# Phase 1: Database & Data Models Expansion — Complete

Phase 1 delivers the **database schema** and **Python data models** required for full 1:1 parity with the Rust backend. No API routes are added yet; those come in Phases 2–4.

## 1. SQL migrations (1:1 with Rust)

**Location:** `edgequake/storage/migrations/001_full_schema.sql`

Single idempotent script that creates:

| Table | Purpose (Rust source) |
|-------|------------------------|
| **tenants** | Multi-tenancy (001/008) |
| **users** | Auth, tenant-scoped (001/007) |
| **api_keys** | API key auth (007) |
| **refresh_tokens** | JWT refresh (007) |
| **workspaces** | Per-tenant workspaces (001/008) |
| **memberships** | User–tenant–workspace (001/008) |
| **documents** | Core docs; status values from 017, workspace content_hash from 023 |
| **chunks** | Document chunks + embedding vector(1536) |
| **entities** | Knowledge graph nodes; is_manual from 006 |
| **relationships** | Knowledge graph edges; is_manual from 006 |
| **tasks** | Async tasks; track_id PK (002), tenant_id/workspace_id (019), circuit_breaker/error (020), status (024) |
| **folders** | Conversation folders (001/010) |
| **conversations** | Chat conversations (001/010) |
| **messages** | Conversation messages (001/010) |
| **conversation_history** | Legacy conversation history (004) |
| **failed_chunks** | Retry queue for failed extractions (021) |
| **pdf_documents** | Raw PDFs + processing state (022) |
| **workspace_metrics_history** | Time-series metrics per workspace (016) |
| **audit_logs** | Audit events (001/012; single table, no partitioning) |
| **cost_usage** | Per-operation cost for /costs/history |
| **budget_settings** | Per-tenant/workspace budget for /costs/budget |

Also created:

- Extensions: `uuid-ossp`, `vector`
- Enums: `document_status_enum`, `audit_event_type_enum`, `audit_result_enum`, `audit_severity_enum`
- RLS context functions: `set_tenant_context`, `current_tenant_id`, `current_workspace_id`, `current_user_id`

**How to apply**

```bash
psql "$DATABASE_URL" -f edgequake_python_backend/edgequake/storage/migrations/001_full_schema.sql
```

## 2. Python models (Pydantic)

**Location:** `edgequake/storage/models/`

| Module | Models |
|--------|--------|
| `auth` | `User`, `ApiKey`, `RefreshToken` |
| `tenant` | `Tenant`, `Workspace`, `Membership` |
| `document` | `Document`, `Chunk` |
| `graph` | `Entity`, `Relationship` |
| `task` | `Task` |
| `conversation` | `Folder`, `Conversation`, `Message`, `ConversationHistory` |
| `support` | `FailedChunk`, `PdfDocument`, `WorkspaceMetricsHistory`, `AuditLog`, `CostUsage`, `BudgetSettings` |

All models use Pydantic `BaseModel` with `model_config = {"from_attributes": True}` for ORM/asyncpg row mapping. Use them for:

- Type-safe CRUD in repositories (Phase 2+)
- Request/response validation in FastAPI
- Serialization to/from JSON

**Usage**

```python
from edgequake.storage.models import User, Document, Task, Conversation, PdfDocument, BudgetSettings
```

## 3. Storage package export

`edgequake.storage` now exposes `models`:

```python
from edgequake.storage import models
from edgequake.storage.models import User, Document
```

## 4. What Phase 1 does *not* do

- **No RLS policies** — The SQL creates tables and indexes only. RLS can be added in a follow-up migration if needed.
- **No repository layer** — CRUD and queries will be implemented in Phase 2 (Auth, Users, Workspaces) and Phase 3 (Documents, Graph, Tasks).
- **No API routes** — Routes and handlers come in Phases 2–4.

## 5. Next: Phase 2

Phase 2 will implement:

- JWT authentication (login, refresh, logout, /auth/me)
- REST endpoints for Users, Tenants, API Keys
- Full Workspace CRUD

using the tables and models defined in Phase 1.
