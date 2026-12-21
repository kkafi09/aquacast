import json
from datetime import UTC, datetime

from pyspark.sql import functions as F

from . import db
from .shared.config import get_settings
from .shared.profiling import track_stage
from .shared.spark import get_spark


def compute_yearly_stats(run_id: str) -> dict:
    """hitung statistik deskriptif per tahun (cpl-5/bk-5) dari effort_cell_month dan anomaly."""
    s = get_settings()
    cm_path = s.gold_dir / "effort_cell_month"
    if not cm_path.exists():
        raise RuntimeError(f"effort_cell_month tidak ditemukan: {cm_path}")

    with track_stage(run_id, "yearly_stats"):
        spark = get_spark("yearly-stats")
        df = spark.read.option("basePath", str(cm_path)).parquet(str(cm_path / "year=*"))
        years = sorted(int(r["year"]) for r in df.select("year").distinct().collect())
        anomalies_by_year: dict[int, int] = {}
        try:
            for y, cnt in db.fetch_all(
                "select year, count(*) from gold.anomaly_monthly "
                "where is_anomaly group by year"
            ):
                anomalies_by_year[int(y)] = int(cnt)
        except Exception:
            pass

        results: dict[int, dict] = {}
        for y in years:
            sub = df.filter(F.col("year") == y)
            pos = sub.filter(F.col("fishing_hours") > 0).withColumn(
                "log_fh", F.log1p(F.col("fishing_hours"))
            )
            agg = pos.agg(
                F.count("*").alias("n_positive"),
                F.sum("fishing_hours").alias("sum_fh"),
                F.avg("fishing_hours").alias("mean"),
                F.stddev_samp("fishing_hours").alias("std"),
                F.variance("fishing_hours").alias("variance"),
                F.min("fishing_hours").alias("min"),
                F.max("fishing_hours").alias("max"),
                F.avg("log_fh").alias("log1p_mean"),
                F.stddev_samp("log_fh").alias("log1p_std"),
                F.countDistinct("cell_ll_lat", "cell_ll_lon").alias("active_cells"),
                F.countDistinct("month").alias("n_months"),
            ).first()
            n_pos = int(agg["n_positive"] or 0)
            active_cells = int(agg["active_cells"] or 0)
            n_months = int(agg["n_months"] or 0)
            panel_total = active_cells * n_months
            zero_count = max(0, panel_total - n_pos)
            zero_share = (zero_count / panel_total) if panel_total > 0 else 0.0
            q_vals = (
                pos.approxQuantile("fishing_hours", [0.25, 0.5, 0.75, 0.95, 0.99], 0.002)
                if n_pos > 0
                else [0.0, 0.0, 0.0, 0.0, 0.0]
            )
            q25, median, q75, p95, p99 = [float(v) for v in q_vals]

            # mode bucket log-rounded sederhana pada distribusi positif
            mode_row = (
                pos.withColumn("bucket", F.floor(F.col("fishing_hours")))
                .groupBy("bucket")
                .count()
                .orderBy(F.col("count").desc(), F.col("bucket").asc())
                .first()
            )
            mode_bucket = int(mode_row["bucket"]) if mode_row else None

            peak = (
                sub.groupBy("month")
                .agg(F.sum("fishing_hours").alias("fh"))
                .orderBy(F.col("fh").desc())
                .first()
            )
            stats = {
                "year": y,
                "active_cells": active_cells,
                "months_observed": n_months,
                "n_positive": n_pos,
                "panel_total": panel_total,
                "zero_count": zero_count,
                "zero_share": round(zero_share, 6),
                "sum_fishing_hours": float(agg["sum_fh"] or 0.0),
                "mean": float(agg["mean"] or 0.0),
                "median": median,
                "mode_bucket_floor": mode_bucket,
                "std": float(agg["std"] or 0.0),
                "variance": float(agg["variance"] or 0.0),
                "min": float(agg["min"] or 0.0),
                "max": float(agg["max"] or 0.0),
                "q25": q25,
                "q75": q75,
                "iqr": q75 - q25,
                "p95": p95,
                "p99": p99,
                "log1p_mean": float(agg["log1p_mean"] or 0.0),
                "log1p_std": float(agg["log1p_std"] or 0.0),
                "peak_month": int(peak["month"]) if peak else None,
                "peak_month_hours": float(peak["fh"]) if peak else None,
                "anomalies_count": anomalies_by_year.get(y, 0),
                "computed_at": datetime.now(UTC).isoformat(timespec="seconds"),
            }
            results[y] = stats
            db.upsert_yearly_stats(y, run_id, stats)

    out_dir = s.data_dir / "_runs" / run_id
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "descriptive_stats.json").write_text(json.dumps(results, indent=2))
    md = [
        f"# Statistik Deskriptif {run_id}",
        "",
        "| Tahun | Sel aktif | Porsi nol | Mean | Median | Std | p95 | p99 | Bulan puncak |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |",
    ]
    for y in sorted(results):
        r = results[y]
        md.append(
            f"| {y} | {r['active_cells']:,} | {r['zero_share']:.2%} | "
            f"{r['mean']:.2f} | {r['median']:.2f} | {r['std']:.2f} | "
            f"{r['p95']:.2f} | {r['p99']:.2f} | {r['peak_month']} |"
        )
    (out_dir / "descriptive_stats.md").write_text("\n".join(md) + "\n")
    return {"run_id": run_id, "years": sorted(results), "count": len(results)}
