from sqlalchemy import (
    BigInteger,
    Boolean,
    Column,
    Date,
    DateTime,
    Double,
    Integer,
    MetaData,
    SmallInteger,
    Table,
    Text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.types import REAL

metadata = MetaData()


def _t(schema: str, name: str, *cols: Column) -> Table:
    return Table(name, metadata, *cols, schema=schema)


effort_monthly = _t(
    "gold",
    "effort_monthly",
    Column("date", Date),
    Column("year", SmallInteger),
    Column("month", SmallInteger),
    Column("flag", Text),
    Column("flag_group", Text),
    Column("geartype", Text),
    Column("geartype_parent", Text),
    Column("hours", Double),
    Column("fishing_hours", Double),
)
effort_grid = _t(
    "gold",
    "effort_grid",
    Column("year", SmallInteger),
    Column("cell_lat", SmallInteger),
    Column("cell_lon", SmallInteger),
    Column("geartype", Text),
    Column("hours", Double),
    Column("fishing_hours", Double),
)
effort_flag_yearly = _t(
    "gold",
    "effort_flag_yearly",
    Column("year", SmallInteger),
    Column("flag", Text),
    Column("flag_group", Text),
    Column("hours", Double),
    Column("fishing_hours", Double),
)
seasonality_monthly = _t(
    "gold",
    "seasonality_monthly",
    Column("year", SmallInteger),
    Column("month", SmallInteger),
    Column("hours", Double),
    Column("fishing_hours", Double),
)
anomaly_monthly = _t(
    "gold",
    "anomaly_monthly",
    Column("date", Date),
    Column("year", SmallInteger),
    Column("month", SmallInteger),
    Column("fishing_hours", Double),
    Column("baseline", Double),
    Column("zscore", Double),
    Column("is_anomaly", Boolean),
)

model_runs = _t(
    "ml",
    "model_runs",
    Column("run_id", Text),
    Column("created_at", DateTime(timezone=True)),
    Column("selected_model", Text),
    Column("is_current", Boolean),
    Column("source_version", Text),
    Column("split", JSONB),
    Column("config", JSONB),
)
model_metrics = _t(
    "ml",
    "model_metrics",
    Column("run_id", Text),
    Column("model", Text),
    Column("is_baseline", Boolean),
    Column("split", Text),
    Column("scope", Text),
    Column("scope_value", Text),
    Column("n", BigInteger),
    Column("mae", Double),
    Column("rmse", Double),
    Column("r2", Double),
    Column("mae_log", Double),
    Column("rmse_log", Double),
    Column("r2_log", Double),
)
feature_importance = _t(
    "ml",
    "feature_importance",
    Column("run_id", Text),
    Column("model", Text),
    Column("feature", Text),
    Column("importance", Double),
    Column("method", Text),
)
predictions_series = _t(
    "ml",
    "predictions_series",
    Column("run_id", Text),
    Column("model", Text),
    Column("month", Date),
    Column("cell_group", Text),
    Column("split", Text),
    Column("n_cells", Integer),
    Column("actual", Double),
    Column("predicted", Double),
)
predictions_cell = _t(
    "ml",
    "predictions_cell",
    Column("run_id", Text),
    Column("month", Date),
    Column("cell_lat", REAL),
    Column("cell_lon", REAL),
    Column("split", Text),
    Column("actual", REAL),
    Column("predicted", REAL),
)

data_version = _t(
    "ops",
    "data_version",
    Column("id", BigInteger),
    Column("kind", Text),
    Column("run_id", Text),
    Column("created_at", DateTime(timezone=True)),
    Column("source_gold_version", BigInteger),
    Column("source_gold_run_id", Text),
    Column("manifest", JSONB),
)
quality_report = _t(
    "ops",
    "quality_report",
    Column("run_id", Text),
    Column("year", SmallInteger),
    Column("status", Text),
    Column("rows_raw", BigInteger),
    Column("rows_silver", BigInteger),
    Column("rows_rejected", BigInteger),
    Column("checks", JSONB),
    Column("created_at", DateTime(timezone=True)),
)
run_summary = _t(
    "ops",
    "run_summary",
    Column("run_id", Text),
    Column("finished_at", DateTime(timezone=True)),
    Column("years_ok", ARRAY(Integer)),
    Column("years_failed", ARRAY(Integer)),
    Column("source_version", Text),
    Column("reconciliation", JSONB),
    Column("years_requested", ARRAY(Integer)),
    Column("years_reused", ARRAY(Integer)),
    Column("years_published", ARRAY(Integer)),
    Column("strict_mode", Boolean),
    Column("gate_ok", Boolean),
    Column("gate_error", Text),
    Column("published", Boolean),
    Column("manifest", JSONB),
    Column("timings", JSONB),
)
pipeline_status = _t(
    "ops",
    "pipeline_status",
    Column("slot", Text),
    Column("job_id", Text),
    Column("year", SmallInteger),
    Column("stage", Text),
    Column("state", Text),
    Column("completed_steps", Integer),
    Column("total_steps", Integer),
    Column("started_at", DateTime(timezone=True)),
    Column("updated_at", DateTime(timezone=True)),
    Column("attempt", Integer),
    Column("message", Text),
    Column("gold_version", BigInteger),
    Column("gold_run_id", Text),
    Column("gold_published_at", DateTime(timezone=True)),
    Column("ml_version", BigInteger),
    Column("ml_run_id", Text),
    Column("ml_source_gold_version", BigInteger),
    Column("ml_state", Text),
    Column("ml_message", Text),
    Column("active_years", ARRAY(Integer)),
)
yearly_stats = _t(
    "ops",
    "yearly_stats",
    Column("year", SmallInteger),
    Column("run_id", Text),
    Column("stats", JSONB),
    Column("updated_at", DateTime(timezone=True)),
)
