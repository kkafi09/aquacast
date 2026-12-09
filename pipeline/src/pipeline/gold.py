import json
from datetime import UTC, datetime

from pyspark.sql import DataFrame, SparkSession, Window
from pyspark.sql import functions as F

from . import db
from .shared.config import get_settings
from .shared.schema import GEARTYPE_PARENT
from .shared.spark import get_spark

STAGING = "gold_next"
LIVE = "gold"
ANOMALY_Z = 2.0


def read_silver(spark: SparkSession) -> DataFrame:
    s = get_settings()
    df = spark.read.option("basePath", str(s.silver_dir)).parquet(str(s.silver_dir / "year=*"))
    mapping = F.create_map(*[F.lit(x) for kv in GEARTYPE_PARENT.items() for x in kv])
    return df.withColumn(
        "geartype_parent", F.coalesce(mapping[F.col("geartype")], F.col("geartype"))
    ).withColumn(
        "flag_group", F.when(F.col("flag").startswith("UNKNOWN"), "unknown").otherwise("known")
    )


def _sums():
    return [
        F.sum("hours").alias("hours"),
        F.sum("fishing_hours").alias("fishing_hours"),
        F.max("mmsi_present").alias("mmsi_present_max"),
    ]


def _write_pg(df: DataFrame, table: str, parts: int = 2) -> None:
    (
        df.coalesce(parts)
        .write.mode("append")
        .jdbc(db.jdbc_url(), f"{STAGING}.{table}", properties=db.jdbc_props())
    )


def _gold_tables(silver: DataFrame) -> dict[str, DataFrame]:
    monthly = silver.groupBy(
        "date", "year", "month", "flag", "flag_group", "geartype", "geartype_parent"
    ).agg(*_sums())
    monthly = monthly.withColumn(
        "fishing_ratio", F.when(F.col("hours") > 0, F.col("fishing_hours") / F.col("hours"))
    )
    grid = (
        silver.withColumn("cell_lat", F.floor("cell_ll_lat").cast("short"))
        .withColumn("cell_lon", F.floor("cell_ll_lon").cast("short"))
        .groupBy("year", "cell_lat", "cell_lon", "geartype", "geartype_parent")
        .agg(*_sums())
    )
    flag_yearly = silver.groupBy("year", "flag", "flag_group").agg(
        *_sums(), F.countDistinct("geartype").cast("short").alias("n_geartypes")
    )
    seasonality = silver.groupBy("year", "month").agg(
        F.sum("hours").alias("hours"), F.sum("fishing_hours").alias("fishing_hours")
    )
    by_month = silver.groupBy("date", "year", "month").agg(F.sum("fishing_hours").alias("fishing_hours"))
    w = Window.partitionBy("month")
    anomaly = (
        by_month.withColumn("baseline", F.avg("fishing_hours").over(w))
        .withColumn("_sd", F.stddev_pop("fishing_hours").over(w))
        .withColumn("_n", F.count("*").over(w))
        .withColumn(
            "zscore",
            F.when((F.col("_n") >= 3) & (F.col("_sd") > 0), (F.col("fishing_hours") - F.col("baseline")) / F.col("_sd")),
        )
        .withColumn("is_anomaly", F.coalesce(F.abs(F.col("zscore")) > ANOMALY_Z, F.lit(False)))
        .drop("_sd", "_n")
    )
    return {
        "effort_monthly": monthly.select(
            "date", "year", "month", "flag", "flag_group", "geartype", "geartype_parent",
            "hours", "fishing_hours", "mmsi_present_max", "fishing_ratio",
        ),
        "effort_grid": grid.select(
            "year", "cell_lat", "cell_lon", "geartype", "geartype_parent",
            "hours", "fishing_hours", "mmsi_present_max",
        ),
        "effort_flag_yearly": flag_yearly.select(
            "year", "flag", "flag_group", "hours", "fishing_hours", "mmsi_present_max", "n_geartypes"
        ),
        "seasonality_monthly": seasonality.select("year", "month", "hours", "fishing_hours"),
        "anomaly_monthly": anomaly.select(
            "date", "year", "month", "fishing_hours", "baseline", "zscore", "is_anomaly"
        ),
    }


def effort_cell_month(silver: DataFrame) -> DataFrame:
    keys = ["date", "year", "month", "cell_ll_lat", "cell_ll_lon"]
    base = silver.groupBy(*keys).agg(
        F.sum("fishing_hours").alias("fishing_hours"),
        F.sum("hours").alias("hours"),
        F.countDistinct("flag").alias("n_flags"),
        F.max("mmsi_present").alias("mmsi_present_max"),
    )
    parent = silver.groupBy(*keys, "geartype_parent").agg(F.sum("hours").alias("parent_hours"))
    top = parent.groupBy(*keys).agg(F.max("parent_hours").alias("top_parent_hours"))
    out = base.join(top, keys).withColumn(
        "top_parent_share",
        F.when(F.col("hours") > 0, F.col("top_parent_hours") / F.col("hours")).otherwise(0.0),
    )
    return out.drop("top_parent_hours")


def build_gold(run_id: str) -> dict:
    s = get_settings()
    spark = get_spark("gold")
    silver = read_silver(spark)

    db.create_schema("gold", STAGING, drop_existing=True)
    sizes = {}
    for table, df in _gold_tables(silver).items():
        _write_pg(df, table)
        sizes[table] = None
    db.add_indexes("gold", STAGING)
    for table in sizes:
        sizes[table] = db.fetch_all(f"select count(*) from {STAGING}.{table}")[0][0]

    out = s.gold_dir / "effort_cell_month"
    effort_cell_month(silver).repartition("year").write.mode("overwrite").partitionBy(
        "year", "month"
    ).parquet(str(out))
    return {"run_id": run_id, "status": "built", "tables": sizes}


def quality_gate(run_id: str) -> dict:
    """rekonsiliasi silver (Spark) dengan gold_next (PostgreSQL); gagal bila tidak cocok."""
    spark = get_spark("gate")
    silver = read_silver(spark)
    tot = silver.agg(F.sum("fishing_hours").alias("fh"), F.sum("hours").alias("h")).first()
    years_silver = sorted(r["year"] for r in silver.select("year").distinct().collect())
    pg = {
        "monthly": db.fetch_all(f"select sum(fishing_hours), sum(hours) from {STAGING}.effort_monthly")[0],
        "grid": db.fetch_all(f"select sum(fishing_hours), sum(hours) from {STAGING}.effort_grid")[0],
        "flag_yearly": db.fetch_all(f"select sum(fishing_hours), sum(hours) from {STAGING}.effort_flag_yearly")[0],
    }
    years_pg = sorted(r[0] for r in db.fetch_all(f"select distinct year from {STAGING}.effort_monthly"))
    checks, failed = [], []

    def close(a, b):
        return abs((a or 0) - (b or 0)) <= 1e-6 * max(abs(b or 0), 1.0)

    for name, (fh, h) in pg.items():
        ok = close(fh, tot["fh"]) and close(h, tot["h"])
        checks.append({"table": name, "fishing_hours": fh, "silver_fishing_hours": tot["fh"], "ok": ok})
        if not ok:
            failed.append(name)
    if years_silver != years_pg:
        failed.append("years")
    checks.append({"table": "years", "silver": years_silver, "gold": years_pg, "ok": years_silver == years_pg})
    result = {"run_id": run_id, "checks": checks, "years": years_silver, "ok": not failed}
    path = get_settings().data_dir / "_runs" / run_id
    path.mkdir(parents=True, exist_ok=True)
    (path / "reconciliation.json").write_text(json.dumps(result, indent=2, default=str))
    if failed:
        raise RuntimeError(f"quality gate gagal: {failed}")
    return result


def swap_gold(run_id: str) -> dict:
    version = db.swap_schema("gold", STAGING, LIVE, run_id)
    return {"run_id": run_id, "data_version": version}


def quality_report(run_id: str, years: list[int], lenient: bool = False) -> dict:
    s = get_settings()
    ok, failed = [], []
    for y in years:
        qp = s.silver_dir / "_quality" / f"{y}.json"
        q = json.loads(qp.read_text()) if qp.exists() else None
        good = q is not None and (lenient or run_id in (q.get("run_id"), q.get("last_seen_run")))
        (ok if good else failed).append(y)
        status = "ok" if good else "failed"
        checks = q["rejected_by_reason"] if q else {}
        db.execute(
            "insert into ops.quality_report (run_id, year, status, rows_raw, rows_silver, rows_rejected, checks) "
            "values (%s,%s,%s,%s,%s,%s,%s::jsonb) on conflict (run_id, year) do update set "
            "status = excluded.status, rows_raw = excluded.rows_raw, rows_silver = excluded.rows_silver, "
            "rows_rejected = excluded.rows_rejected, checks = excluded.checks, created_at = now()",
            (
                run_id, y, status,
                q and q["rows_raw"], q and q["rows_silver"], q and q["rows_rejected"],
                json.dumps(checks),
            ),
        )
    rec = s.data_dir / "_runs" / run_id / "reconciliation.json"
    recon = json.loads(rec.read_text()) if rec.exists() else {}
    manifest = json.loads((s.raw_dir / "manifest.json").read_text()) if (s.raw_dir / "manifest.json").exists() else {}
    version = manifest.get("record", {}).get("version")
    db.execute(
        "insert into ops.run_summary (run_id, years_ok, years_failed, source_version, reconciliation) "
        "values (%s,%s,%s,%s,%s::jsonb) on conflict (run_id) do update set years_ok = excluded.years_ok, "
        "years_failed = excluded.years_failed, source_version = excluded.source_version, "
        "reconciliation = excluded.reconciliation, finished_at = now()",
        (run_id, ok, failed, version, json.dumps(recon, default=str)),
    )
    md = [f"# Laporan kualitas {run_id}", f"Dibuat: {datetime.now(UTC).isoformat(timespec='seconds')}", ""]
    md += [f"- Tahun sukses: {ok}", f"- Tahun gagal: {failed}", f"- Versi sumber: {version}", ""]
    out = s.data_dir / "_runs" / run_id
    out.mkdir(parents=True, exist_ok=True)
    (out / "quality.md").write_text("\n".join(md))
    return {"run_id": run_id, "years_ok": ok, "years_failed": failed}
