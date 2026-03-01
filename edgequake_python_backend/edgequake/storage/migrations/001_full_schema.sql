-- ============================================================================
-- EdgeQuake Python Backend — Full schema (1:1 with Rust migrations 001–024)
-- Run once: psql "$DATABASE_URL" -f 001_full_schema.sql
-- ============================================================================

SET search_path = public;

-- Extensions
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
CREATE EXTENSION IF NOT EXISTS "vector";

-- Enums (match Rust)
DO $$ BEGIN
    CREATE TYPE document_status_enum AS ENUM (
        'pending', 'processing', 'chunking', 'extracting', 'embedding', 'indexing',
        'completed', 'indexed', 'failed', 'cancelled'
    );
EXCEPTION WHEN duplicate_object THEN NULL;
END $$;

DO $$ BEGIN
    CREATE TYPE audit_event_type_enum AS ENUM (
        'Authentication', 'Authorization', 'DocumentUpload', 'DocumentQuery',
        'GraphTraversal', 'TenantAccess', 'WorkspaceAccess', 'RateLimitExceeded',
        'SecurityViolation', 'DataExport', 'ConfigChange'
    );
EXCEPTION WHEN duplicate_object THEN NULL;
END $$;

DO $$ BEGIN
    CREATE TYPE audit_result_enum AS ENUM ('Success', 'Failure', 'Blocked', 'Warning');
EXCEPTION WHEN duplicate_object THEN NULL;
END $$;

DO $$ BEGIN
    CREATE TYPE audit_severity_enum AS ENUM ('Low', 'Medium', 'High', 'Critical');
EXCEPTION WHEN duplicate_object THEN NULL;
END $$;

-- ----------------------------------------------------------------------------
-- Tenants
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS tenants (
    tenant_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name VARCHAR(255) NOT NULL,
    slug VARCHAR(100) UNIQUE,
    description TEXT,
    plan VARCHAR(50) DEFAULT 'free',
    max_workspaces INT DEFAULT 5,
    max_users INT DEFAULT 10,
    settings JSONB NOT NULL DEFAULT '{}',
    metadata JSONB NOT NULL DEFAULT '{}',
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT valid_plan CHECK (plan IN ('free', 'basic', 'pro', 'enterprise'))
);

CREATE INDEX IF NOT EXISTS idx_tenants_slug ON tenants(slug) WHERE slug IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_tenants_active ON tenants(is_active) WHERE is_active = TRUE;

-- ----------------------------------------------------------------------------
-- Users (tenant-scoped)
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS users (
    user_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID NOT NULL REFERENCES tenants(tenant_id) ON DELETE CASCADE,
    email VARCHAR(255),
    username VARCHAR(100),
    display_name VARCHAR(255),
    password_hash VARCHAR(255),
    role VARCHAR(50) NOT NULL DEFAULT 'user',
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    failed_login_attempts INT DEFAULT 0,
    locked_until TIMESTAMPTZ,
    last_login_at TIMESTAMPTZ,
    metadata JSONB NOT NULL DEFAULT '{}',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT users_email_unique UNIQUE (tenant_id, email),
    CONSTRAINT users_username_unique UNIQUE (tenant_id, username),
    CONSTRAINT valid_user_role CHECK (role IN ('admin', 'user', 'readonly'))
);

CREATE INDEX IF NOT EXISTS idx_users_tenant ON users(tenant_id);
CREATE INDEX IF NOT EXISTS idx_users_email ON users(email) WHERE email IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_users_role ON users(role);

-- ----------------------------------------------------------------------------
-- API Keys
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS api_keys (
    key_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    key_hash TEXT NOT NULL,
    key_prefix VARCHAR(20) NOT NULL,
    name VARCHAR(255),
    scopes TEXT[],
    rate_limit_tier VARCHAR(20),
    is_active BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    last_used_at TIMESTAMPTZ,
    expires_at TIMESTAMPTZ,
    metadata JSONB
);

CREATE INDEX IF NOT EXISTS idx_api_keys_user ON api_keys(user_id);
CREATE INDEX IF NOT EXISTS idx_api_keys_prefix ON api_keys(key_prefix);
CREATE INDEX IF NOT EXISTS idx_api_keys_active ON api_keys(is_active);

-- ----------------------------------------------------------------------------
-- Refresh Tokens
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS refresh_tokens (
    token_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    token_hash TEXT NOT NULL,
    expires_at TIMESTAMPTZ NOT NULL,
    revoked BOOLEAN DEFAULT FALSE,
    revoked_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    user_agent TEXT,
    ip_address INET
);

CREATE INDEX IF NOT EXISTS idx_refresh_tokens_user ON refresh_tokens(user_id);
CREATE INDEX IF NOT EXISTS idx_refresh_tokens_expires ON refresh_tokens(expires_at);

-- ----------------------------------------------------------------------------
-- Workspaces
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS workspaces (
    workspace_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID NOT NULL REFERENCES tenants(tenant_id) ON DELETE CASCADE,
    name VARCHAR(255) NOT NULL,
    slug VARCHAR(100),
    description TEXT,
    settings JSONB NOT NULL DEFAULT '{}',
    metadata JSONB NOT NULL DEFAULT '{}',
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT workspaces_slug_unique UNIQUE (tenant_id, slug)
);

CREATE INDEX IF NOT EXISTS idx_workspaces_tenant ON workspaces(tenant_id);
CREATE INDEX IF NOT EXISTS idx_workspaces_slug ON workspaces(tenant_id, slug) WHERE slug IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_workspaces_active ON workspaces(is_active);

-- ----------------------------------------------------------------------------
-- Memberships
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS memberships (
    membership_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID NOT NULL REFERENCES tenants(tenant_id) ON DELETE CASCADE,
    workspace_id UUID REFERENCES workspaces(workspace_id) ON DELETE CASCADE,
    user_id UUID NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    role VARCHAR(50) NOT NULL DEFAULT 'member',
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    joined_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    metadata JSONB,
    CONSTRAINT memberships_unique UNIQUE (user_id, tenant_id, workspace_id),
    CONSTRAINT valid_membership_role CHECK (role IN ('owner', 'admin', 'member', 'readonly'))
);

CREATE INDEX IF NOT EXISTS idx_memberships_user ON memberships(user_id);
CREATE INDEX IF NOT EXISTS idx_memberships_tenant ON memberships(tenant_id);
CREATE INDEX IF NOT EXISTS idx_memberships_workspace ON memberships(workspace_id);

-- ----------------------------------------------------------------------------
-- Documents (with full status enum from 017)
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS documents (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID REFERENCES tenants(tenant_id) ON DELETE CASCADE,
    workspace_id UUID REFERENCES workspaces(workspace_id) ON DELETE CASCADE,
    title TEXT NOT NULL DEFAULT 'Untitled',
    content TEXT NOT NULL,
    content_hash VARCHAR(64),
    metadata JSONB NOT NULL DEFAULT '{}',
    file_path TEXT,
    file_size_bytes BIGINT,
    content_type VARCHAR(100),
    status VARCHAR(32) NOT NULL DEFAULT 'pending',
    track_id VARCHAR(50),
    error_message TEXT,
    processing_time_ms INTEGER,
    chunk_count INTEGER DEFAULT 0,
    entity_count INTEGER DEFAULT 0,
    relationship_count INTEGER DEFAULT 0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT documents_valid_status CHECK (status IN (
        'pending', 'processing', 'chunking', 'extracting', 'embedding', 'indexing',
        'completed', 'indexed', 'failed', 'cancelled'
    ))
);

CREATE INDEX IF NOT EXISTS idx_documents_tenant_workspace ON documents(tenant_id, workspace_id);
CREATE INDEX IF NOT EXISTS idx_documents_status ON documents(status);
CREATE INDEX IF NOT EXISTS idx_documents_created_at ON documents(created_at DESC);
CREATE INDEX IF NOT EXISTS idx_documents_content_hash ON documents(content_hash) WHERE content_hash IS NOT NULL;
CREATE UNIQUE INDEX IF NOT EXISTS idx_documents_workspace_content_hash_unique
    ON documents(workspace_id, content_hash)
    WHERE workspace_id IS NOT NULL AND content_hash IS NOT NULL AND status IN ('indexed', 'completed');

-- ----------------------------------------------------------------------------
-- Chunks
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS chunks (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    document_id UUID NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    tenant_id UUID REFERENCES tenants(tenant_id) ON DELETE CASCADE,
    workspace_id UUID REFERENCES workspaces(workspace_id) ON DELETE CASCADE,
    content TEXT NOT NULL,
    chunk_index INTEGER NOT NULL,
    start_offset INTEGER,
    end_offset INTEGER,
    token_count INTEGER,
    embedding vector(1536),
    metadata JSONB DEFAULT '{}',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT chunks_unique_doc_index UNIQUE (document_id, chunk_index)
);

CREATE INDEX IF NOT EXISTS idx_chunks_document ON chunks(document_id);
CREATE INDEX IF NOT EXISTS idx_chunks_tenant_workspace ON chunks(tenant_id, workspace_id);

-- ----------------------------------------------------------------------------
-- Entities
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS entities (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID REFERENCES tenants(tenant_id) ON DELETE CASCADE,
    workspace_id UUID REFERENCES workspaces(workspace_id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    entity_type TEXT NOT NULL,
    description TEXT,
    embedding vector(1536),
    source_ids UUID[],
    is_manual BOOLEAN NOT NULL DEFAULT FALSE,
    manual_created_at TIMESTAMPTZ,
    manual_created_by VARCHAR(255),
    last_manual_edit_at TIMESTAMPTZ,
    last_manual_edit_by VARCHAR(255),
    metadata JSONB DEFAULT '{}',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT entities_unique_name UNIQUE NULLS NOT DISTINCT (tenant_id, workspace_id, name)
);

CREATE INDEX IF NOT EXISTS idx_entities_tenant_workspace ON entities(tenant_id, workspace_id);
CREATE INDEX IF NOT EXISTS idx_entities_type ON entities(entity_type);
CREATE INDEX IF NOT EXISTS idx_entities_name ON entities(name);

-- ----------------------------------------------------------------------------
-- Relationships
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS relationships (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    source_id UUID NOT NULL REFERENCES entities(id) ON DELETE CASCADE,
    target_id UUID NOT NULL REFERENCES entities(id) ON DELETE CASCADE,
    tenant_id UUID REFERENCES tenants(tenant_id) ON DELETE CASCADE,
    workspace_id UUID REFERENCES workspaces(workspace_id) ON DELETE CASCADE,
    relation_type TEXT NOT NULL,
    description TEXT,
    weight REAL DEFAULT 1.0,
    keywords TEXT[],
    source_chunk_ids UUID[],
    is_manual BOOLEAN NOT NULL DEFAULT FALSE,
    manual_created_at TIMESTAMPTZ,
    manual_created_by VARCHAR(255),
    last_manual_edit_at TIMESTAMPTZ,
    last_manual_edit_by VARCHAR(255),
    metadata JSONB DEFAULT '{}',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT relationships_unique UNIQUE NULLS NOT DISTINCT (tenant_id, workspace_id, source_id, target_id, relation_type)
);

CREATE INDEX IF NOT EXISTS idx_relationships_tenant_workspace ON relationships(tenant_id, workspace_id);
CREATE INDEX IF NOT EXISTS idx_relationships_source ON relationships(source_id);
CREATE INDEX IF NOT EXISTS idx_relationships_target ON relationships(target_id);
CREATE INDEX IF NOT EXISTS idx_relationships_type ON relationships(relation_type);

-- ----------------------------------------------------------------------------
-- Tasks (track_id PK style from 002; + tenant_id, workspace_id, circuit breaker from 019/020/024)
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS tasks (
    track_id VARCHAR(50) PRIMARY KEY,
    task_type VARCHAR(20) NOT NULL,
    status VARCHAR(20) NOT NULL,
    tenant_id UUID REFERENCES tenants(tenant_id) ON DELETE CASCADE,
    workspace_id UUID REFERENCES workspaces(workspace_id) ON DELETE CASCADE,
    created_at TIMESTAMPTZ DEFAULT NOW() NOT NULL,
    updated_at TIMESTAMPTZ DEFAULT NOW() NOT NULL,
    started_at TIMESTAMPTZ,
    completed_at TIMESTAMPTZ,
    error_message TEXT,
    error JSONB,
    retry_count INTEGER DEFAULT 0 NOT NULL,
    max_retries INTEGER DEFAULT 3 NOT NULL,
    consecutive_timeout_failures INTEGER DEFAULT 0 NOT NULL,
    circuit_breaker_tripped BOOLEAN DEFAULT FALSE NOT NULL,
    task_data JSONB NOT NULL,
    metadata JSONB,
    progress JSONB,
    result JSONB,
    CONSTRAINT tasks_valid_status CHECK (status IN ('pending', 'processing', 'indexed', 'failed', 'cancelled')),
    CONSTRAINT valid_task_type CHECK (task_type IN ('upload', 'insert', 'scan', 'reindex'))
);

CREATE INDEX IF NOT EXISTS idx_tasks_status ON tasks(status, created_at);
CREATE INDEX IF NOT EXISTS idx_tasks_type ON tasks(task_type);
CREATE INDEX IF NOT EXISTS idx_tasks_created ON tasks(created_at DESC);
CREATE INDEX IF NOT EXISTS idx_tasks_tenant_workspace ON tasks(tenant_id, workspace_id);
CREATE INDEX IF NOT EXISTS idx_tasks_circuit_breaker ON tasks(circuit_breaker_tripped, status);

-- ----------------------------------------------------------------------------
-- Folders
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS folders (
    folder_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID NOT NULL REFERENCES tenants(tenant_id) ON DELETE CASCADE,
    workspace_id UUID REFERENCES workspaces(workspace_id) ON DELETE SET NULL,
    user_id UUID NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    name VARCHAR(255) NOT NULL,
    parent_id UUID REFERENCES folders(folder_id) ON DELETE CASCADE,
    position INTEGER NOT NULL DEFAULT 0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT unique_folder_name_in_parent UNIQUE (tenant_id, user_id, parent_id, name)
);

CREATE INDEX IF NOT EXISTS idx_folders_tenant_user ON folders(tenant_id, user_id);
CREATE INDEX IF NOT EXISTS idx_folders_parent ON folders(parent_id);

-- ----------------------------------------------------------------------------
-- Conversations
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS conversations (
    conversation_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID NOT NULL REFERENCES tenants(tenant_id) ON DELETE CASCADE,
    workspace_id UUID REFERENCES workspaces(workspace_id) ON DELETE SET NULL,
    user_id UUID NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    title VARCHAR(500) NOT NULL DEFAULT 'New Conversation',
    mode VARCHAR(50) NOT NULL DEFAULT 'hybrid',
    is_pinned BOOLEAN NOT NULL DEFAULT FALSE,
    is_archived BOOLEAN NOT NULL DEFAULT FALSE,
    folder_id UUID REFERENCES folders(folder_id) ON DELETE SET NULL,
    share_id VARCHAR(64) UNIQUE,
    meta JSONB NOT NULL DEFAULT '{}',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT valid_conversation_mode CHECK (mode IN ('local', 'global', 'hybrid', 'naive', 'mix'))
);

CREATE INDEX IF NOT EXISTS idx_conversations_tenant_user ON conversations(tenant_id, user_id, updated_at DESC);
CREATE INDEX IF NOT EXISTS idx_conversations_workspace ON conversations(workspace_id, updated_at DESC) WHERE workspace_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_conversations_folder ON conversations(folder_id) WHERE folder_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_conversations_share ON conversations(share_id) WHERE share_id IS NOT NULL;

-- ----------------------------------------------------------------------------
-- Messages
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS messages (
    message_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    conversation_id UUID NOT NULL REFERENCES conversations(conversation_id) ON DELETE CASCADE,
    parent_id UUID REFERENCES messages(message_id) ON DELETE SET NULL,
    role VARCHAR(20) NOT NULL,
    content TEXT NOT NULL,
    mode VARCHAR(50),
    tokens_used INTEGER,
    duration_ms INTEGER,
    thinking_time_ms INTEGER,
    context JSONB,
    is_error BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT valid_message_role CHECK (role IN ('user', 'assistant', 'system'))
);

CREATE INDEX IF NOT EXISTS idx_messages_conversation ON messages(conversation_id, created_at ASC);
CREATE INDEX IF NOT EXISTS idx_messages_parent ON messages(parent_id) WHERE parent_id IS NOT NULL;

-- ----------------------------------------------------------------------------
-- Conversation history (legacy, 004)
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS conversation_history (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    conversation_id UUID NOT NULL,
    message_index INTEGER NOT NULL,
    role VARCHAR(20) NOT NULL,
    content TEXT NOT NULL,
    metadata JSONB,
    tenant_id UUID,
    workspace_id UUID,
    created_at TIMESTAMPTZ DEFAULT NOW() NOT NULL,
    CONSTRAINT valid_ch_role CHECK (role IN ('user', 'assistant', 'system')),
    CONSTRAINT unique_conversation_message UNIQUE (conversation_id, message_index)
);

CREATE INDEX IF NOT EXISTS idx_conversation_history_conversation_id ON conversation_history(conversation_id, message_index);
CREATE INDEX IF NOT EXISTS idx_conversation_history_tenant_workspace ON conversation_history(tenant_id, workspace_id);

-- ----------------------------------------------------------------------------
-- Failed chunks (021)
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS failed_chunks (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    document_id VARCHAR(255) NOT NULL,
    workspace_id UUID NOT NULL,
    tenant_id UUID,
    chunk_index INTEGER NOT NULL,
    chunk_id VARCHAR(255) NOT NULL,
    error_message TEXT NOT NULL,
    was_timeout BOOLEAN NOT NULL DEFAULT FALSE,
    retry_attempts INTEGER NOT NULL DEFAULT 0,
    processing_time_ms BIGINT,
    status VARCHAR(32) NOT NULL DEFAULT 'pending',
    failed_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    retry_scheduled_at TIMESTAMPTZ,
    last_retry_at TIMESTAMPTZ,
    resolved_at TIMESTAMPTZ,
    UNIQUE(document_id, chunk_index, failed_at)
);

CREATE INDEX IF NOT EXISTS idx_failed_chunks_document_id ON failed_chunks(document_id);
CREATE INDEX IF NOT EXISTS idx_failed_chunks_workspace_pending ON failed_chunks(workspace_id, status) WHERE status = 'pending';

-- ----------------------------------------------------------------------------
-- PDF documents (022)
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS pdf_documents (
    pdf_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    workspace_id UUID NOT NULL REFERENCES workspaces(workspace_id) ON DELETE CASCADE,
    document_id UUID UNIQUE REFERENCES documents(id) ON DELETE CASCADE,
    filename VARCHAR(512) NOT NULL,
    content_type VARCHAR(100) NOT NULL DEFAULT 'application/pdf',
    file_size_bytes BIGINT NOT NULL,
    sha256_checksum VARCHAR(64) NOT NULL,
    page_count INTEGER,
    pdf_data BYTEA NOT NULL,
    processing_status VARCHAR(50) NOT NULL DEFAULT 'pending',
    extraction_method VARCHAR(50),
    vision_model VARCHAR(100),
    markdown_content TEXT,
    extraction_errors JSONB,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    processed_at TIMESTAMPTZ,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT valid_pdf_processing_status CHECK (processing_status IN ('pending', 'processing', 'completed', 'failed')),
    CONSTRAINT valid_extraction_method CHECK (extraction_method IS NULL OR extraction_method IN ('text', 'vision', 'hybrid')),
    CONSTRAINT valid_pdf_file_size CHECK (file_size_bytes > 0 AND file_size_bytes <= 104857600),
    CONSTRAINT valid_checksum_format CHECK (sha256_checksum ~ '^[a-f0-9]{64}$')
);

CREATE INDEX IF NOT EXISTS idx_pdf_documents_workspace ON pdf_documents(workspace_id);
CREATE INDEX IF NOT EXISTS idx_pdf_documents_status ON pdf_documents(processing_status);
CREATE INDEX IF NOT EXISTS idx_pdf_documents_created ON pdf_documents(created_at DESC);
CREATE INDEX IF NOT EXISTS idx_pdf_documents_checksum ON pdf_documents(sha256_checksum);
CREATE INDEX IF NOT EXISTS idx_pdf_documents_document_id ON pdf_documents(document_id) WHERE document_id IS NOT NULL;

-- ----------------------------------------------------------------------------
-- Workspace metrics history (016)
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS workspace_metrics_history (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    workspace_id UUID NOT NULL REFERENCES workspaces(workspace_id) ON DELETE CASCADE,
    recorded_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    trigger_type TEXT NOT NULL DEFAULT 'event',
    document_count BIGINT NOT NULL DEFAULT 0,
    chunk_count BIGINT NOT NULL DEFAULT 0,
    entity_count BIGINT NOT NULL DEFAULT 0,
    relationship_count BIGINT NOT NULL DEFAULT 0,
    embedding_count BIGINT NOT NULL DEFAULT 0,
    storage_bytes BIGINT NOT NULL DEFAULT 0
);

CREATE INDEX IF NOT EXISTS idx_metrics_workspace_time ON workspace_metrics_history(workspace_id, recorded_at DESC);
CREATE INDEX IF NOT EXISTS idx_metrics_recorded_at ON workspace_metrics_history(recorded_at);

-- ----------------------------------------------------------------------------
-- Audit logs (non-partitioned for portability; 012/001)
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS audit_logs (
    id UUID NOT NULL DEFAULT gen_random_uuid(),
    timestamp TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    tenant_id VARCHAR(255) NOT NULL,
    workspace_id VARCHAR(255),
    user_id VARCHAR(255),
    event_type VARCHAR(100) NOT NULL,
    event_category VARCHAR(100) NOT NULL,
    event_action VARCHAR(255) NOT NULL,
    resource_type VARCHAR(100),
    resource_id VARCHAR(255),
    result VARCHAR(20) NOT NULL,
    severity VARCHAR(20) NOT NULL DEFAULT 'Medium',
    ip_address INET,
    user_agent TEXT,
    request_id VARCHAR(100),
    session_id VARCHAR(100),
    metadata JSONB DEFAULT '{}',
    error_message TEXT,
    duration_ms INTEGER,
    PRIMARY KEY (id, timestamp)
);

CREATE INDEX IF NOT EXISTS idx_audit_logs_tenant_timestamp ON audit_logs(tenant_id, timestamp DESC);

-- ----------------------------------------------------------------------------
-- Cost usage (for /costs/history and /costs/summary parity)
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS cost_usage (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID REFERENCES tenants(tenant_id) ON DELETE CASCADE,
    workspace_id UUID REFERENCES workspaces(workspace_id) ON DELETE CASCADE,
    operation_type VARCHAR(50) NOT NULL,
    model VARCHAR(255),
    input_tokens INTEGER DEFAULT 0,
    output_tokens INTEGER DEFAULT 0,
    cost_usd DECIMAL(18, 8) NOT NULL DEFAULT 0,
    recorded_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    metadata JSONB
);

CREATE INDEX IF NOT EXISTS idx_cost_usage_tenant_time ON cost_usage(tenant_id, recorded_at DESC);
CREATE INDEX IF NOT EXISTS idx_cost_usage_workspace_time ON cost_usage(workspace_id, recorded_at DESC);

-- ----------------------------------------------------------------------------
-- Budget settings (for /costs/budget GET/PATCH parity)
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS budget_settings (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID NOT NULL REFERENCES tenants(tenant_id) ON DELETE CASCADE,
    workspace_id UUID REFERENCES workspaces(workspace_id) ON DELETE SET NULL,
    monthly_budget_usd DECIMAL(12, 2) NOT NULL DEFAULT 100.0,
    alert_threshold_percent INTEGER DEFAULT 80,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE(tenant_id, workspace_id)
);

CREATE INDEX IF NOT EXISTS idx_budget_settings_tenant ON budget_settings(tenant_id);

-- ----------------------------------------------------------------------------
-- RLS context functions (for use by API layer)
-- ----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION set_tenant_context(
    p_tenant_id UUID,
    p_workspace_id UUID DEFAULT NULL,
    p_user_id UUID DEFAULT NULL
)
RETURNS void AS $$
BEGIN
    PERFORM set_config('app.current_tenant_id', COALESCE(p_tenant_id::text, ''), true);
    PERFORM set_config('app.current_workspace_id', COALESCE(p_workspace_id::text, ''), true);
    PERFORM set_config('app.current_user_id', COALESCE(p_user_id::text, ''), true);
END;
$$ LANGUAGE plpgsql SECURITY DEFINER;

CREATE OR REPLACE FUNCTION current_tenant_id()
RETURNS UUID AS $$
BEGIN
    RETURN NULLIF(current_setting('app.current_tenant_id', true), '')::UUID;
EXCEPTION WHEN OTHERS THEN
    RETURN NULL;
END;
$$ LANGUAGE plpgsql STABLE;

CREATE OR REPLACE FUNCTION current_workspace_id()
RETURNS UUID AS $$
BEGIN
    RETURN NULLIF(current_setting('app.current_workspace_id', true), '')::UUID;
EXCEPTION WHEN OTHERS THEN
    RETURN NULL;
END;
$$ LANGUAGE plpgsql STABLE;

CREATE OR REPLACE FUNCTION current_user_id()
RETURNS UUID AS $$
BEGIN
    RETURN NULLIF(current_setting('app.current_user_id', true), '')::UUID;
EXCEPTION WHEN OTHERS THEN
    RETURN NULL;
END;
$$ LANGUAGE plpgsql STABLE;

-- Success
DO $$ BEGIN
    RAISE NOTICE '001_full_schema: EdgeQuake full schema applied (1:1 with Rust).';
END $$;
