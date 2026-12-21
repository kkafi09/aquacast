-- schema internal untuk impor otomatis; tidak diberikan hak baca ke dashboard_ro
CREATE SCHEMA IF NOT EXISTS imports;

CREATE TABLE IF NOT EXISTS imports.jobs (
    job_id               text PRIMARY KEY,
    year                 smallint NOT NULL,
    source_kind          text NOT NULL,             -- upload | local_catalog
    archive_name         text NOT NULL,
    sha256               text NOT NULL,
    md5                  text,
    size_bytes           bigint NOT NULL,
    idempotency_key      text,
    operator_name        text NOT NULL,
    stage                text NOT NULL,
    state                text NOT NULL,             -- queued | running | retrying | succeeded | failed
    attempt              integer NOT NULL DEFAULT 0,
    max_attempts         integer NOT NULL DEFAULT 3,
    dag_run_id           text,
    ml_dag_run_id        text,
    source_gold_version  bigint,
    output_gold_version  bigint,
    output_ml_version    bigint,
    error_code           text,
    error_message        text,
    workspace_path       text,
    created_at           timestamptz NOT NULL DEFAULT now(),
    started_at           timestamptz,
    updated_at           timestamptz NOT NULL DEFAULT now(),
    finished_at          timestamptz
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_imports_jobs_idempotency
    ON imports.jobs (idempotency_key)
    WHERE idempotency_key IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_imports_jobs_state_created
    ON imports.jobs (state, created_at);
CREATE INDEX IF NOT EXISTS idx_imports_jobs_year_state
    ON imports.jobs (year, state);

CREATE TABLE IF NOT EXISTS imports.job_events (
    id              bigserial PRIMARY KEY,
    job_id          text NOT NULL REFERENCES imports.jobs (job_id) ON DELETE CASCADE,
    stage           text NOT NULL,
    state           text NOT NULL,
    attempt         integer NOT NULL DEFAULT 0,
    completed_steps integer,
    total_steps     integer,
    message         text,
    detail          jsonb,
    created_at      timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_imports_events_job_id
    ON imports.job_events (job_id, id);

CREATE TABLE IF NOT EXISTS imports.operator_sessions (
    token_hash      text PRIMARY KEY,
    operator_name   text NOT NULL,
    csrf_token      text NOT NULL,
    expires_at      timestamptz NOT NULL,
    created_at      timestamptz NOT NULL DEFAULT now()
);
