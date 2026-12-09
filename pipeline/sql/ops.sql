CREATE SCHEMA IF NOT EXISTS ops;

CREATE TABLE IF NOT EXISTS ops.data_version (
    id          bigserial PRIMARY KEY,
    kind        text NOT NULL,              -- gold | ml
    run_id      text NOT NULL,
    created_at  timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS ops.profile (
    year        smallint PRIMARY KEY,
    profile     jsonb NOT NULL,
    updated_at  timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS ops.quality_report (
    run_id      text NOT NULL,
    year        smallint NOT NULL,
    status      text NOT NULL,              -- ok | failed
    rows_raw    bigint,
    rows_silver bigint,
    rows_rejected bigint,
    checks      jsonb NOT NULL,
    created_at  timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (run_id, year)
);

CREATE TABLE IF NOT EXISTS ops.run_summary (
    run_id      text PRIMARY KEY,
    finished_at timestamptz NOT NULL DEFAULT now(),
    years_ok    integer[] NOT NULL,
    years_failed integer[] NOT NULL,
    source_version text,
    reconciliation jsonb NOT NULL
);
