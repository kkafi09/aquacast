CREATE INDEX ON {schema}.model_metrics (run_id, model);
CREATE INDEX ON {schema}.feature_importance (run_id, model);
CREATE INDEX ON {schema}.predictions_series (run_id, model, month);
CREATE INDEX ON {schema}.predictions_cell (month, cell_lat, cell_lon);
