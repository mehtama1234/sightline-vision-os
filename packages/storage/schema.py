"""Canonical SQLite & PostgreSQL 16 + pgvector DDL for Sightline Vision OS v2."""

from __future__ import annotations

SQLITE_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS media_assets (
    tenant_principal_id TEXT NOT NULL,
    asset_id TEXT NOT NULL,
    payload_sha256 TEXT NOT NULL,
    media_type TEXT NOT NULL,
    storage_uri TEXT NOT NULL,
    filename TEXT,
    content_type TEXT,
    byte_size INTEGER NOT NULL DEFAULT 0,
    c2pa_verified INTEGER NOT NULL,
    c2pa_manifest_json TEXT NOT NULL,
    registered_at TEXT NOT NULL,
    PRIMARY KEY (tenant_principal_id, payload_sha256),
    UNIQUE (tenant_principal_id, asset_id)
);

CREATE TABLE IF NOT EXISTS pipeline_runs (
    tenant_principal_id TEXT NOT NULL DEFAULT 'sightline-local-default',
    run_id TEXT PRIMARY KEY,
    product TEXT NOT NULL,
    input_sha256 TEXT NOT NULL,
    model_id TEXT NOT NULL,
    params_hash TEXT NOT NULL,
    worker_mode TEXT NOT NULL,
    gate_status TEXT NOT NULL,
    review_status TEXT NOT NULL,
    claims_allowed INTEGER NOT NULL,
    bundle_sha256 TEXT NOT NULL,
    response_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_pipeline_runs_product_created
    ON pipeline_runs (product, created_at DESC);

CREATE TABLE IF NOT EXISTS grounded_claims (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT NOT NULL,
    claim_id TEXT NOT NULL,
    claim_text TEXT NOT NULL,
    bbox_norm_json TEXT NOT NULL,
    confidence REAL NOT NULL,
    swap_test_pass INTEGER NOT NULL,
    claims_allowed INTEGER NOT NULL,
    FOREIGN KEY(run_id) REFERENCES pipeline_runs(run_id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_grounded_claims_run_id
    ON grounded_claims (run_id);

CREATE TABLE IF NOT EXISTS meaning_reviews (
    tenant_principal_id TEXT NOT NULL DEFAULT 'sightline-local-default',
    schema_version TEXT NOT NULL,
    review_id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL,
    claim_id TEXT NOT NULL,
    bundle_sha256 TEXT NOT NULL,
    idempotency_key TEXT NOT NULL UNIQUE,
    reviewer_id TEXT NOT NULL,
    decision TEXT NOT NULL CHECK (decision IN ('approve', 'revise', 'reject')),
    review_status TEXT NOT NULL,
    claims_allowed INTEGER NOT NULL,
    rationale TEXT NOT NULL,
    receipt_sha256 TEXT NOT NULL UNIQUE,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_meaning_reviews_run_created
    ON meaning_reviews (run_id, created_at ASC);

CREATE TRIGGER IF NOT EXISTS meaning_reviews_reject_update
BEFORE UPDATE ON meaning_reviews
BEGIN
    SELECT RAISE(ABORT, 'meaning_reviews is append-only');
END;

CREATE TRIGGER IF NOT EXISTS meaning_reviews_reject_delete
BEFORE DELETE ON meaning_reviews
BEGIN
    SELECT RAISE(ABORT, 'meaning_reviews is append-only');
END;

CREATE TABLE IF NOT EXISTS learning_consent_events (
    tenant_principal_id TEXT NOT NULL,
    consent_id TEXT NOT NULL,
    event_index INTEGER NOT NULL CHECK (event_index >= 1),
    event_id TEXT NOT NULL,
    event_sha256 TEXT NOT NULL,
    event_json TEXT NOT NULL,
    PRIMARY KEY (tenant_principal_id, consent_id, event_index),
    UNIQUE (tenant_principal_id, event_id)
);

CREATE TRIGGER IF NOT EXISTS learning_consent_events_reject_update
BEFORE UPDATE ON learning_consent_events
BEGIN
    SELECT RAISE(ABORT, 'learning_consent_events is append-only');
END;

CREATE TRIGGER IF NOT EXISTS learning_consent_events_reject_delete
BEFORE DELETE ON learning_consent_events
BEGIN
    SELECT RAISE(ABORT, 'learning_consent_events is append-only');
END;

CREATE TABLE IF NOT EXISTS learning_data_handling_policies (
    tenant_principal_id TEXT NOT NULL,
    policy_revision TEXT NOT NULL,
    policy_sha256 TEXT NOT NULL,
    policy_json TEXT NOT NULL,
    PRIMARY KEY (tenant_principal_id, policy_revision)
);

CREATE TRIGGER IF NOT EXISTS learning_data_handling_policies_reject_update
BEFORE UPDATE ON learning_data_handling_policies
BEGIN
    SELECT RAISE(ABORT, 'learning_data_handling_policies is append-only');
END;

CREATE TRIGGER IF NOT EXISTS learning_data_handling_policies_reject_delete
BEFORE DELETE ON learning_data_handling_policies
BEGIN
    SELECT RAISE(ABORT, 'learning_data_handling_policies is append-only');
END;

CREATE TABLE IF NOT EXISTS learning_dataset_revisions (
    tenant_principal_id TEXT NOT NULL,
    dataset_id TEXT NOT NULL,
    revision INTEGER NOT NULL CHECK (revision >= 1),
    revision_id TEXT NOT NULL,
    manifest_sha256 TEXT NOT NULL,
    manifest_json TEXT NOT NULL,
    PRIMARY KEY (tenant_principal_id, dataset_id, revision),
    UNIQUE (tenant_principal_id, dataset_id, revision_id)
);

CREATE TRIGGER IF NOT EXISTS learning_dataset_revisions_reject_update
BEFORE UPDATE ON learning_dataset_revisions
BEGIN
    SELECT RAISE(ABORT, 'learning_dataset_revisions is append-only');
END;

CREATE TRIGGER IF NOT EXISTS learning_dataset_revisions_reject_delete
BEFORE DELETE ON learning_dataset_revisions
BEGIN
    SELECT RAISE(ABORT, 'learning_dataset_revisions is append-only');
END;

CREATE TABLE IF NOT EXISTS learning_evaluation_results (
    tenant_principal_id TEXT NOT NULL,
    evaluation_id TEXT NOT NULL,
    result_sha256 TEXT NOT NULL,
    result_json TEXT NOT NULL,
    PRIMARY KEY (tenant_principal_id, evaluation_id)
);

CREATE TRIGGER IF NOT EXISTS learning_evaluation_results_reject_update
BEFORE UPDATE ON learning_evaluation_results
BEGIN
    SELECT RAISE(ABORT, 'learning_evaluation_results is append-only');
END;

CREATE TRIGGER IF NOT EXISTS learning_evaluation_results_reject_delete
BEFORE DELETE ON learning_evaluation_results
BEGIN
    SELECT RAISE(ABORT, 'learning_evaluation_results is append-only');
END;

CREATE TABLE IF NOT EXISTS evidence_bundles (
    tenant_principal_id TEXT NOT NULL DEFAULT 'sightline-local-default',
    bundle_sha256 TEXT PRIMARY KEY,
    run_id TEXT NOT NULL,
    product TEXT NOT NULL,
    input_sha256 TEXT NOT NULL,
    gate_status TEXT NOT NULL,
    bundle_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS flywheel_links (
    tenant_principal_id TEXT NOT NULL DEFAULT 'sightline-local-default',
    link_id TEXT PRIMARY KEY,
    chain_id TEXT NOT NULL,
    step_index INTEGER NOT NULL,
    source_product TEXT NOT NULL,
    target_product TEXT NOT NULL,
    parent_bundle_sha256 TEXT NOT NULL,
    child_bundle_sha256 TEXT NOT NULL,
    source_run_id TEXT NOT NULL,
    target_run_id TEXT NOT NULL,
    redaction_policy_version TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_flywheel_links_chain_id
    ON flywheel_links (chain_id, step_index);
"""

POSTGRES_GPU_JOB_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS gpu_tenant_budget_policies (
    tenant_principal_id TEXT PRIMARY KEY,
    policy_revision TEXT NOT NULL,
    per_job_limit_usd NUMERIC(18, 8) NOT NULL CHECK (per_job_limit_usd >= 0),
    daily_limit_usd NUMERIC(18, 8) NOT NULL CHECK (daily_limit_usd >= 0),
    max_active_jobs INTEGER NOT NULL CHECK (max_active_jobs BETWEEN 1 AND 100000)
);

CREATE TABLE IF NOT EXISTS gpu_job_reservations (
    job_id UUID PRIMARY KEY,
    tenant_principal_id TEXT NOT NULL,
    idempotency_key TEXT NOT NULL,
    request_sha256 CHAR(64) NOT NULL,
    job_json JSONB NOT NULL,
    worker_pool TEXT NOT NULL,
    quote_json JSONB NOT NULL,
    decision_json JSONB NOT NULL,
    status TEXT NOT NULL CHECK (status IN
        ('queued', 'rejected', 'leased', 'succeeded', 'failed', 'cancelled')),
    cancellation_requested BOOLEAN NOT NULL DEFAULT FALSE,
    utc_day DATE NOT NULL,
    created_at TIMESTAMPTZ NOT NULL,
    attempt_count INTEGER NOT NULL DEFAULT 0 CHECK (attempt_count >= 0),
    lease_owner TEXT,
    lease_token UUID,
    lease_until TIMESTAMPTZ,
    UNIQUE (tenant_principal_id, idempotency_key)
);

CREATE INDEX IF NOT EXISTS idx_gpu_job_reservations_budget
    ON gpu_job_reservations (tenant_principal_id, utc_day, status);
CREATE INDEX IF NOT EXISTS idx_gpu_job_reservations_queue
    ON gpu_job_reservations (status, created_at, job_id);
CREATE INDEX IF NOT EXISTS idx_gpu_job_reservations_tenant_created_job
    ON gpu_job_reservations (tenant_principal_id, created_at DESC, job_id DESC);
CREATE UNIQUE INDEX IF NOT EXISTS idx_gpu_job_reservations_id_tenant
    ON gpu_job_reservations (job_id, tenant_principal_id);

CREATE TABLE IF NOT EXISTS gpu_job_events (
    event_sequence BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    job_id UUID NOT NULL,
    tenant_principal_id TEXT NOT NULL,
    event_type TEXT NOT NULL CHECK (event_type IN
        ('submitted', 'admission_rejected', 'lease_claimed', 'lease_recovered',
         'cancellation_requested', 'cancellation_acknowledged', 'queued_cancelled',
         'attempt_succeeded', 'attempt_failed')),
    status TEXT NOT NULL,
    attempt_count INTEGER NOT NULL CHECK (attempt_count >= 0),
    actor_principal_id TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL,
    chain_index INTEGER NOT NULL CHECK (chain_index >= 1),
    previous_event_sha256 CHAR(64),
    event_sha256 CHAR(64) NOT NULL,
    UNIQUE (tenant_principal_id, job_id, chain_index),
    FOREIGN KEY (job_id, tenant_principal_id)
        REFERENCES gpu_job_reservations(job_id, tenant_principal_id) ON DELETE RESTRICT
);
CREATE INDEX IF NOT EXISTS idx_gpu_job_events_tenant_job_sequence
    ON gpu_job_events (tenant_principal_id, job_id, event_sequence);

CREATE TABLE IF NOT EXISTS gpu_cost_settlements (
    settlement_sequence BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    tenant_principal_id TEXT NOT NULL,
    job_id UUID NOT NULL,
    provider_id TEXT NOT NULL,
    receipt_id UUID NOT NULL,
    attempt_count INTEGER NOT NULL CHECK (attempt_count BETWEEN 1 AND 3),
    receipt_sha256 CHAR(64) NOT NULL,
    receipt_json JSONB NOT NULL,
    recorded_at TIMESTAMPTZ NOT NULL,
    UNIQUE (tenant_principal_id, provider_id, receipt_id),
    UNIQUE (tenant_principal_id, job_id, attempt_count),
    FOREIGN KEY (job_id, tenant_principal_id)
        REFERENCES gpu_job_reservations(job_id, tenant_principal_id) ON DELETE RESTRICT
);
"""

POSTGRES_SCHEMA_SQL = """
CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS media_assets (
    tenant_principal_id TEXT NOT NULL,
    asset_id TEXT NOT NULL,
    payload_sha256 TEXT NOT NULL,
    media_type TEXT NOT NULL,
    storage_uri TEXT NOT NULL,
    filename TEXT,
    content_type TEXT,
    byte_size BIGINT NOT NULL DEFAULT 0,
    c2pa_verified BOOLEAN NOT NULL,
    c2pa_manifest_json JSONB NOT NULL,
    embedding vector(1024),
    registered_at TIMESTAMPTZ NOT NULL
);

CREATE TABLE IF NOT EXISTS pipeline_runs (
    tenant_principal_id TEXT NOT NULL DEFAULT 'sightline-local-default',
    run_id TEXT PRIMARY KEY,
    product TEXT NOT NULL,
    input_sha256 TEXT NOT NULL,
    model_id TEXT NOT NULL,
    params_hash TEXT NOT NULL,
    worker_mode TEXT NOT NULL,
    gate_status TEXT NOT NULL,
    review_status TEXT NOT NULL,
    claims_allowed BOOLEAN NOT NULL,
    bundle_sha256 TEXT NOT NULL,
    response_json JSONB NOT NULL,
    created_at TIMESTAMPTZ NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_pipeline_runs_product_created
    ON pipeline_runs (product, created_at DESC);

CREATE TABLE IF NOT EXISTS grounded_claims (
    id BIGSERIAL PRIMARY KEY,
    run_id TEXT NOT NULL REFERENCES pipeline_runs(run_id) ON DELETE CASCADE,
    claim_id TEXT NOT NULL,
    claim_text TEXT NOT NULL,
    bbox_norm_json JSONB NOT NULL,
    confidence DOUBLE PRECISION NOT NULL,
    swap_test_pass BOOLEAN NOT NULL,
    claims_allowed BOOLEAN NOT NULL,
    embedding vector(1024)
);

CREATE INDEX IF NOT EXISTS idx_grounded_claims_run_id
    ON grounded_claims (run_id);

CREATE TABLE IF NOT EXISTS meaning_reviews (
    tenant_principal_id TEXT NOT NULL DEFAULT 'sightline-local-default',
    schema_version TEXT NOT NULL,
    review_id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL,
    claim_id TEXT NOT NULL,
    bundle_sha256 TEXT NOT NULL,
    idempotency_key TEXT NOT NULL UNIQUE,
    reviewer_id TEXT NOT NULL,
    decision TEXT NOT NULL CHECK (decision IN ('approve', 'revise', 'reject')),
    review_status TEXT NOT NULL,
    claims_allowed BOOLEAN NOT NULL,
    rationale TEXT NOT NULL,
    receipt_sha256 TEXT NOT NULL UNIQUE,
    created_at TIMESTAMPTZ NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_meaning_reviews_run_created
    ON meaning_reviews (run_id, created_at ASC);

CREATE OR REPLACE FUNCTION reject_meaning_review_mutation()
RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'meaning_reviews is append-only';
END;
$$;

DROP TRIGGER IF EXISTS meaning_reviews_reject_mutation ON meaning_reviews;
CREATE TRIGGER meaning_reviews_reject_mutation
BEFORE UPDATE OR DELETE ON meaning_reviews
FOR EACH ROW EXECUTE FUNCTION reject_meaning_review_mutation();

CREATE TABLE IF NOT EXISTS learning_consent_events (
    tenant_principal_id TEXT NOT NULL,
    consent_id TEXT NOT NULL,
    event_index INTEGER NOT NULL CHECK (event_index >= 1),
    event_id TEXT NOT NULL,
    event_sha256 CHAR(64) NOT NULL,
    event_json JSONB NOT NULL,
    PRIMARY KEY (tenant_principal_id, consent_id, event_index),
    UNIQUE (tenant_principal_id, event_id)
);

CREATE OR REPLACE FUNCTION reject_learning_consent_event_mutation()
RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'learning_consent_events is append-only';
END;
$$;

DROP TRIGGER IF EXISTS learning_consent_events_reject_mutation ON learning_consent_events;
CREATE TRIGGER learning_consent_events_reject_mutation
BEFORE UPDATE OR DELETE ON learning_consent_events
FOR EACH ROW EXECUTE FUNCTION reject_learning_consent_event_mutation();

CREATE TABLE IF NOT EXISTS learning_data_handling_policies (
    tenant_principal_id TEXT NOT NULL,
    policy_revision TEXT NOT NULL,
    policy_sha256 CHAR(64) NOT NULL,
    policy_json JSONB NOT NULL,
    PRIMARY KEY (tenant_principal_id, policy_revision)
);

CREATE OR REPLACE FUNCTION reject_learning_data_handling_policy_mutation()
RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'learning_data_handling_policies is append-only';
END;
$$;

DROP TRIGGER IF EXISTS learning_data_handling_policies_reject_mutation ON learning_data_handling_policies;
CREATE TRIGGER learning_data_handling_policies_reject_mutation
BEFORE UPDATE OR DELETE ON learning_data_handling_policies
FOR EACH ROW EXECUTE FUNCTION reject_learning_data_handling_policy_mutation();

CREATE TABLE IF NOT EXISTS learning_dataset_revisions (
    tenant_principal_id TEXT NOT NULL,
    dataset_id TEXT NOT NULL,
    revision INTEGER NOT NULL CHECK (revision >= 1),
    revision_id TEXT NOT NULL,
    manifest_sha256 CHAR(64) NOT NULL,
    manifest_json JSONB NOT NULL,
    PRIMARY KEY (tenant_principal_id, dataset_id, revision),
    UNIQUE (tenant_principal_id, dataset_id, revision_id)
);

CREATE OR REPLACE FUNCTION reject_learning_dataset_revision_mutation()
RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'learning_dataset_revisions is append-only';
END;
$$;

DROP TRIGGER IF EXISTS learning_dataset_revisions_reject_mutation ON learning_dataset_revisions;
CREATE TRIGGER learning_dataset_revisions_reject_mutation
BEFORE UPDATE OR DELETE ON learning_dataset_revisions
FOR EACH ROW EXECUTE FUNCTION reject_learning_dataset_revision_mutation();

CREATE TABLE IF NOT EXISTS learning_evaluation_results (
    tenant_principal_id TEXT NOT NULL,
    evaluation_id TEXT NOT NULL,
    result_sha256 CHAR(64) NOT NULL,
    result_json JSONB NOT NULL,
    PRIMARY KEY (tenant_principal_id, evaluation_id)
);

CREATE OR REPLACE FUNCTION reject_learning_evaluation_result_mutation()
RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'learning_evaluation_results is append-only';
END;
$$;

DROP TRIGGER IF EXISTS learning_evaluation_results_reject_mutation ON learning_evaluation_results;
CREATE TRIGGER learning_evaluation_results_reject_mutation
BEFORE UPDATE OR DELETE ON learning_evaluation_results
FOR EACH ROW EXECUTE FUNCTION reject_learning_evaluation_result_mutation();

CREATE TABLE IF NOT EXISTS evidence_bundles (
    tenant_principal_id TEXT NOT NULL DEFAULT 'sightline-local-default',
    bundle_sha256 TEXT PRIMARY KEY,
    run_id TEXT NOT NULL,
    product TEXT NOT NULL,
    input_sha256 TEXT NOT NULL,
    gate_status TEXT NOT NULL,
    bundle_json JSONB NOT NULL,
    created_at TIMESTAMPTZ NOT NULL
);

CREATE TABLE IF NOT EXISTS flywheel_links (
    tenant_principal_id TEXT NOT NULL DEFAULT 'sightline-local-default',
    link_id TEXT PRIMARY KEY,
    chain_id TEXT NOT NULL,
    step_index INTEGER NOT NULL,
    source_product TEXT NOT NULL,
    target_product TEXT NOT NULL,
    parent_bundle_sha256 TEXT NOT NULL,
    child_bundle_sha256 TEXT NOT NULL,
    source_run_id TEXT NOT NULL,
    target_run_id TEXT NOT NULL,
    redaction_policy_version TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_flywheel_links_chain_id
    ON flywheel_links (chain_id, step_index);
"""

POSTGRES_SCHEMA_SQL = f"{POSTGRES_SCHEMA_SQL}\n{POSTGRES_GPU_JOB_SCHEMA_SQL}"
