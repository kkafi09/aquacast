-- dijalankan untuk schema {schema} (ml atau ml_next)
CREATE SCHEMA {schema};

CREATE TABLE {schema}.model_runs (
    run_id          text PRIMARY KEY,
    created_at      timestamptz NOT NULL DEFAULT now(),
    selected_model  text,
    is_current      boolean NOT NULL DEFAULT false,
    source_version  text,
    split           jsonb NOT NULL,
    config          jsonb NOT NULL
);

CREATE TABLE {schema}.model_metrics (
    run_id          text NOT NULL,
    model           text NOT NULL,
    is_baseline     boolean NOT NULL,
    split           text NOT NULL,          -- val | test
    scope           text NOT NULL,          -- overall | year | cell_group
    scope_value     text NOT NULL,
    n               bigint NOT NULL,
    mae             double precision,
    rmse            double precision,
    r2              double precision,
    mae_log         double precision,
    rmse_log        double precision,
    r2_log          double precision
);

CREATE TABLE {schema}.feature_importance (
    run_id          text NOT NULL,
    model           text NOT NULL,
    feature         text NOT NULL,
    importance      double precision NOT NULL,
    method          text NOT NULL            -- gain | permutation | coef
);

CREATE TABLE {schema}.predictions_series (
    run_id          text NOT NULL,
    model           text NOT NULL,
    month           date NOT NULL,
    cell_group      text NOT NULL,           -- all | low | mid | high
    split           text NOT NULL,           -- val | test | extra
    n_cells         integer NOT NULL,
    actual          double precision NOT NULL,
    predicted       double precision NOT NULL
);

CREATE TABLE {schema}.predictions_cell (
    run_id          text NOT NULL,
    month           date NOT NULL,           -- bulan target
    cell_lat        real NOT NULL,
    cell_lon        real NOT NULL,
    split           text NOT NULL,           -- test | extra | forecast
    actual          real,
    predicted       real NOT NULL
);
