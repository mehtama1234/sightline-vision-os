"""Canonical SQLite & PostgreSQL 16 + pgvector DDL for Sightline Vision OS v2."""

from __future__ import annotations

SQLITE_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS media_assets (
    asset_id TEXT PRIMARY KEY,
    payload_sha256 TEXT UNIQUE NOT NULL,
    media_type TEXT NOT NULL,
    storage_uri TEXT NOT NULL,
    filename TEXT,
    content_type TEXT,
    byte_size INTEGER NOT NULL DEFAULT 0,
    c2pa_verified INTEGER NOT NULL,
    c2pa_manifest_json TEXT NOT NULL,
    registered_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS pipeline_runs (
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

CREATE TABLE IF NOT EXISTS evidence_bundles (
    bundle_sha256 TEXT PRIMARY KEY,
    run_id TEXT NOT NULL,
    product TEXT NOT NULL,
    input_sha256 TEXT NOT NULL,
    gate_status TEXT NOT NULL,
    bundle_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS flywheel_links (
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

POSTGRES_SCHEMA_SQL = """
CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS media_assets (
    asset_id TEXT PRIMARY KEY,
    payload_sha256 TEXT UNIQUE NOT NULL,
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

CREATE TABLE IF NOT EXISTS evidence_bundles (
    bundle_sha256 TEXT PRIMARY KEY,
    run_id TEXT NOT NULL,
    product TEXT NOT NULL,
    input_sha256 TEXT NOT NULL,
    gate_status TEXT NOT NULL,
    bundle_json JSONB NOT NULL,
    created_at TIMESTAMPTZ NOT NULL
);

CREATE TABLE IF NOT EXISTS flywheel_links (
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
