import json
from datetime import UTC, datetime
from pathlib import Path

from pyspark import StorageLevel
from pyspark.sql import Window
from pyspark.sql import functions as F

from .events import emit_event
from .ingest import read_manifest, silver_md5
from .shared.config import get_settings
from .shared.profiling import track_stage
from .shared.schema import KEY_COLUMNS, MEASURE_COLUMNS, spark_schema
from .shared.spark import get_spark

REASONS = [
    "null_key",
    "null_measure",
    "wrong_year",
    "negative_value",
    "fishing_gt_hours",
    "out_of_range",
    "duplicate",
]
GRAIN = ["date", "cell_ll_lat", "cell_ll_lon", "flag", "geartype"]


def _classify(df, year: int):
    null_key = F.lit(False)
    for c in KEY_COLUMNS:
        null_key = null_key | F.col(c).isNull()
    null_measure = F.lit(False)
    for c in MEASURE_COLUMNS:
        null_measure = null_measure | F.col(c).isNull()
    negative = (F.col("hours") < 0) | (F.col("fishing_hours") < 0) | (F.col("mmsi_present") < 0)
    out_of_range = (
        (F.col("cell_ll_lat") < -90)
        | (F.col("cell_ll_lat") > 90)
        | (F.col("cell_ll_lon") < -180)
        | (F.col("cell_ll_lon") > 180)
    )
    reason = (
        F.when(null_key, "null_key")
        .when(null_measure, "null_measure")
        .when(F.col("year") != year, "wrong_year")
        .when(negative, "negative_value")
        .when(F.col("fishing_hours") > F.col("hours") + 1e-6, "fishing_gt_hours")
        .when(out_of_range, "out_of_range")
    )
    df = df.withColumn("reject_reason", reason)
    # duplikat pada grain: baris pertama dipertahankan
    w = Window.partitionBy(*GRAIN).orderBy(F.col("hours").desc())
    ranked = df.withColumn("_rn", F.when(F.col("reject_reason").isNull(), F.row_number().over(w)))
    return ranked.withColumn(
        "reject_reason",
        F.when(F.col("_rn") > 1, "duplicate").otherwise(F.col("reject_reason")),
    ).drop("_rn")


def _source_md5(year: int, workspace_dir: Path | None) -> str | None:
    if workspace_dir:
        meta_path = workspace_dir / f"ingest_{year}.json"
        if meta_path.exists():
            return json.loads(meta_path.read_text()).get("md5")
    return read_manifest()["years"].get(str(year), {}).get("md5")


def silver(
    year: int,
    run_id: str,
    force: bool = False,
    *,
    workspace_dir: Path | None = None,
    job_id: str | None = None,
) -> dict:
    s = get_settings()
    silver_root = (workspace_dir / "silver") if workspace_dir else s.silver_dir
    raw = (workspace_dir / "raw" / str(year)) if workspace_dir else (s.raw_dir / str(year))
    qpath = silver_root / "_quality" / f"{year}.json"
    md5 = _source_md5(year, workspace_dir)

    if (
        not force
        and not workspace_dir
        and md5
        and silver_md5(year, silver_root) == md5
        and any((silver_root / f"year={year}").glob("month=*"))
    ):
        q = json.loads(qpath.read_text())
        q["last_seen_run"] = run_id
        qpath.write_text(json.dumps(q, indent=2))
        return {"year": year, "status": "reused", "months_present": q.get("months_present", [])}

    if not list(raw.glob("*.csv")):
        raise RuntimeError(f"tidak ada CSV raw untuk {year}; jalankan ingest dulu")

    emit_event(
        job_id,
        "pengolahan",
        "running",
        year=year,
        completed_steps=2,
        total_steps=7,
        message=f"Membersihkan data {year} dengan PySpark",
    )
    with track_stage(run_id, f"silver_{year}") as timing:
        spark = get_spark(f"silver-{year}")
        df = (
            spark.read.option("header", "true")
            .option("mode", "PERMISSIVE")
            .option("dateFormat", "yyyy-MM-dd")
            .schema(spark_schema())
            .csv(str(raw / "*.csv"))
        )
        classified = _classify(df, year).persist(StorageLevel.DISK_ONLY)
        try:
            counts = {
                r["reject_reason"]: r["count"]
                for r in classified.groupBy("reject_reason").count().collect()
            }
            rows_raw = sum(counts.values())
            rejected = {k: v for k, v in counts.items() if k is not None}
            rows_rejected = sum(rejected.values())
            rows_silver = rows_raw - rows_rejected

            good = classified.filter(F.col("reject_reason").isNull()).drop("reject_reason")
            months_present = sorted(
                int(r["month"]) for r in good.select("month").distinct().collect()
            )
            good.repartition("month").write.mode("overwrite").partitionBy(
                "year", "month"
            ).parquet(str(silver_root))
            bad = classified.filter(F.col("reject_reason").isNotNull())
            bad.coalesce(1).write.mode("overwrite").parquet(
                str(silver_root / "_rejected" / f"year={year}")
            )
        finally:
            classified.unpersist()

        timing["rows_raw"] = rows_raw
        timing["rows_silver"] = rows_silver

    missing_months = [m for m in range(1, 13) if m not in months_present]
    result = {
        "year": year,
        "run_id": run_id,
        "last_seen_run": run_id,
        "source_md5": md5,
        "rows_raw": rows_raw,
        "rows_silver": rows_silver,
        "rows_rejected": rows_rejected,
        "months_present": months_present,
        "missing_months": missing_months,
        "rejected_by_reason": {r: rejected.get(r, 0) for r in REASONS},
        "finished_at": datetime.now(UTC).isoformat(timespec="seconds"),
    }
    qpath.parent.mkdir(parents=True, exist_ok=True)
    qpath.write_text(json.dumps(result, indent=2))
    if rows_silver + rows_rejected != rows_raw:
        raise RuntimeError(f"{year}: silver + rejected != raw")
    return {
        "year": year,
        "status": "built",
        "rows_raw": rows_raw,
        "rows_silver": rows_silver,
        "rows_rejected": rows_rejected,
        "months_present": months_present,
        "missing_months": missing_months,
    }
