CREATE INDEX ON {schema}.effort_monthly (year, month);
CREATE INDEX ON {schema}.effort_monthly (flag);
CREATE INDEX ON {schema}.effort_monthly (geartype);
CREATE INDEX ON {schema}.effort_grid (year, geartype);
CREATE INDEX ON {schema}.effort_grid (cell_lat, cell_lon);
CREATE INDEX ON {schema}.effort_flag_yearly (year, fishing_hours DESC);
CREATE INDEX ON {schema}.seasonality_monthly (year, month);
CREATE INDEX ON {schema}.anomaly_monthly (date);
