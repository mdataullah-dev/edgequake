# EdgeQuake Python Backend — Database Migrations

Migrations mirror the Rust backend schema (1:1) for full API parity.

## Apply migrations

With PostgreSQL running and `DATABASE_URL` set:

```bash
psql "$DATABASE_URL" -f edgequake/storage/migrations/001_full_schema.sql
```

Or use the Python runner (if implemented):

```bash
python -m edgequake.storage.migrations.run "$DATABASE_URL"
```

## Order

- `001_full_schema.sql` — Full schema: extensions, enums, tenants, users, api_keys, refresh_tokens, workspaces, memberships, documents, chunks, entities, relationships, tasks, folders, conversations, messages, conversation_history, failed_chunks, pdf_documents, workspace_metrics_history, audit_logs, cost_usage, budget_settings.

Schema is idempotent (`CREATE TABLE IF NOT EXISTS`, etc.).
