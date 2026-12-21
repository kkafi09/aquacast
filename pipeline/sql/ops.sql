CREATE SCHEMA IF NOT EXISTS ops;

CREATE TABLE IF NOT EXISTS ops.data_version (
    id                  bigserial PRIMARY KEY,
    kind                text NOT NULL,              -- gold | ml
    run_id              text NOT NULL,
    created_at          timestamptz NOT NULL DEFAULT now()
);
ALTER TABLE ops.data_version ADD COLUMN IF NOT EXISTS source_gold_version bigint;
ALTER TABLE ops.data_version ADD COLUMN IF NOT EXISTS source_gold_run_id text;
ALTER TABLE ops.data_version ADD COLUMN IF NOT EXISTS manifest jsonb;

CREATE TABLE IF NOT EXISTS ops.profile (
    year        smallint PRIMARY KEY,
    profile     jsonb NOT NULL,
    updated_at  timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS ops.quality_report (
    run_id          text NOT NULL,
    year            smallint NOT NULL,
    status          text NOT NULL,              -- ok | reused | failed
    rows_raw        bigint,
    rows_silver     bigint,
    rows_rejected   bigint,
    checks          jsonb NOT NULL,
    created_at      timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (run_id, year)
);

CREATE TABLE IF NOT EXISTS ops.run_summary (
    run_id          text PRIMARY KEY,
    finished_at     timestamptz NOT NULL DEFAULT now(),
    years_ok        integer[] NOT NULL,
    years_failed    integer[] NOT NULL,
    source_version  text,
    reconciliation  jsonb NOT NULL
);
ALTER TABLE ops.run_summary ADD COLUMN IF NOT EXISTS years_requested integer[];
ALTER TABLE ops.run_summary ADD COLUMN IF NOT EXISTS years_reused integer[];
ALTER TABLE ops.run_summary ADD COLUMN IF NOT EXISTS years_published integer[];
ALTER TABLE ops.run_summary ADD COLUMN IF NOT EXISTS strict_mode boolean DEFAULT false;
ALTER TABLE ops.run_summary ADD COLUMN IF NOT EXISTS gate_ok boolean;
ALTER TABLE ops.run_summary ADD COLUMN IF NOT EXISTS gate_error text;
ALTER TABLE ops.run_summary ADD COLUMN IF NOT EXISTS published boolean DEFAULT false;
ALTER TABLE ops.run_summary ADD COLUMN IF NOT EXISTS manifest jsonb;
ALTER TABLE ops.run_summary ADD COLUMN IF NOT EXISTS timings jsonb;

CREATE TABLE IF NOT EXISTS ops.pipeline_status (
    slot                    text PRIMARY KEY DEFAULT 'active',
    job_id                  text,
    year                    smallint,
    stage                   text,
    state                   text NOT NULL DEFAULT 'idle',
    completed_steps         integer,
    total_steps             integer,
    started_at              timestamptz,
    updated_at              timestamptz NOT NULL DEFAULT now(),
    attempt                 integer NOT NULL DEFAULT 0,
    message                 text,
    gold_version            bigint,
    gold_run_id             text,
    gold_published_at       timestamptz,
    ml_version              bigint,
    ml_run_id               text,
    ml_source_gold_version  bigint,
    ml_state                text NOT NULL DEFAULT 'idle',
    ml_message              text,
    active_years            integer[]
);

INSERT INTO ops.pipeline_status (slot) VALUES ('active') ON CONFLICT (slot) DO NOTHING;

CREATE TABLE IF NOT EXISTS ops.yearly_stats (
    year        smallint PRIMARY KEY,
    run_id      text NOT NULL,
    stats       jsonb NOT NULL,
    updated_at  timestamptz NOT NULL DEFAULT now()
);
