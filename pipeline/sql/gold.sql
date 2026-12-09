-- dijalankan untuk schema {schema} (gold atau gold_next)
CREATE SCHEMA {schema};

CREATE TABLE {schema}.effort_monthly (
    date            date NOT NULL,
    year            smallint NOT NULL,
    month           smallint NOT NULL,
    flag            text NOT NULL,
    flag_group      text NOT NULL,
    geartype        text NOT NULL,
    geartype_parent text NOT NULL,
    hours           double precision NOT NULL,
    fishing_hours   double precision NOT NULL,
    mmsi_present_max integer NOT NULL,
    fishing_ratio   double precision
);

CREATE TABLE {schema}.effort_grid (
    year            smallint NOT NULL,
    cell_lat        smallint NOT NULL,
    cell_lon        smallint NOT NULL,
    geartype        text NOT NULL,
    geartype_parent text NOT NULL,
    hours           double precision NOT NULL,
    fishing_hours   double precision NOT NULL,
    mmsi_present_max integer NOT NULL
);

CREATE TABLE {schema}.effort_flag_yearly (
    year            smallint NOT NULL,
    flag            text NOT NULL,
    flag_group      text NOT NULL,
    hours           double precision NOT NULL,
    fishing_hours   double precision NOT NULL,
    mmsi_present_max integer NOT NULL,
    n_geartypes     smallint NOT NULL
);

CREATE TABLE {schema}.seasonality_monthly (
    year            smallint NOT NULL,
    month           smallint NOT NULL,
    hours           double precision NOT NULL,
    fishing_hours   double precision NOT NULL
);

CREATE TABLE {schema}.anomaly_monthly (
    date            date NOT NULL,
    year            smallint NOT NULL,
    month           smallint NOT NULL,
    fishing_hours   double precision NOT NULL,
    baseline        double precision NOT NULL,
    zscore          double precision,
    is_anomaly      boolean NOT NULL
);
