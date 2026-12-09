import json
from dataclasses import asdict, dataclass

from pyspark.sql import DataFrame, SparkSession, Window
from pyspark.sql import functions as F

from .shared.config import get_settings
from .shared.spark import get_spark

FEATURES = [
    "fh_t",
    "fh_lag1",
    "fh_lag2",
    "fh_ma3",
    "fh_ma12",
    "fh_same_month_ly",
    "month_sin",
    "month_cos",
    "trend_idx",
    "lat",
    "lon",
    "n_flags",
    "top_parent_share",
    "mmsi_present_max",
]
LOG_FEATURES = ["fh_t", "fh_lag1", "fh_lag2", "fh_ma3", "fh_ma12", "fh_same_month_ly"]
BASELINES = {"naive": "fh_t", "seasonal_naive": "fh_same_month_ly", "moving_avg3": "fh_ma3"}


@dataclass
class Split:
    train_end: int = 2020
    val_end: int = 2022
    test_end: int = 2023

    def check(self) -> None:
        if not (self.train_end < self.val_end < self.test_end):
            raise ValueError("split harus berurutan: train_end < val_end < test_end")

    def label(self, year: int) -> str:
        if year <= self.train_end:
            return "train"
        if year <= self.val_end:
            return "val"
        if year <= self.test_end:
            return "test"
        return "extra"


def compute_features(cell_month: DataFrame, active_cells: DataFrame) -> DataFrame:
    """fitur per sel dan bulan t (hanya memakai data sampai t); target = fishing_hours bulan t+1.

    cell_month: date, cell_ll_lat, cell_ll_lon, fishing_hours, n_flags, top_parent_share,
    mmsi_present_max. active_cells: cell_ll_lat, cell_ll_lon.
    """
    spark = cell_month.sparkSession
    bounds = cell_month.agg(F.min("date").alias("lo"), F.max("date").alias("hi")).first()
    months = spark.range(1).select(
        F.explode(F.sequence(F.lit(bounds["lo"]), F.lit(bounds["hi"]), F.expr("interval 1 month"))).alias("date")
    )
    dense = (
        active_cells.crossJoin(months)
        .join(cell_month, ["date", "cell_ll_lat", "cell_ll_lon"], "left")
        .select(
            "date",
            "cell_ll_lat",
            "cell_ll_lon",
            F.coalesce("fishing_hours", F.lit(0.0)).alias("fh_t"),
            F.coalesce("n_flags", F.lit(0)).alias("n_flags"),
            F.coalesce("top_parent_share", F.lit(0.0)).alias("top_parent_share"),
            F.coalesce("mmsi_present_max", F.lit(0)).alias("mmsi_present_max"),
        )
    )
    cell = ["cell_ll_lat", "cell_ll_lon"]
    w = Window.partitionBy(*cell).orderBy("date")
    w3 = w.rowsBetween(-2, 0)
    w12 = w.rowsBetween(-11, 0)
    out = (
        dense.withColumn("_rn", F.row_number().over(w))
        .withColumn("fh_lag1", F.lag("fh_t", 1).over(w))
        .withColumn("fh_lag2", F.lag("fh_t", 2).over(w))
        .withColumn("fh_ma3", F.avg("fh_t").over(w3))
        .withColumn("fh_ma12", F.avg("fh_t").over(w12))
        .withColumn("fh_same_month_ly", F.lag("fh_t", 11).over(w))
        .withColumn("target", F.lead("fh_t", 1).over(w))
        .filter(F.col("_rn") >= 12)
    )
    tgt_month = F.month(F.add_months(F.col("date"), 1))
    angle = 2 * F.lit(3.141592653589793) * tgt_month / 12.0
    out = (
        out.withColumn("month_sin", F.sin(angle))
        .withColumn("month_cos", F.cos(angle))
        .withColumn("trend_idx", F.year("date") - 2012 + F.month("date") / 12.0)
        .withColumn("lat", F.col("cell_ll_lat"))
        .withColumn("lon", F.col("cell_ll_lon"))
        .withColumn("target_date", F.add_months(F.col("date"), 1))
        .drop("_rn")
    )
    cols = ["date", "target_date", "cell_ll_lat", "cell_ll_lon", "target", *FEATURES]
    out = out.select(*cols)
    for c in ["target", *FEATURES]:
        out = out.withColumn(c, F.col(c).cast("float"))
    return out


def active_cells(cell_month: DataFrame, train_end: int) -> DataFrame:
    return (
        cell_month.filter((F.year("date") <= train_end) & (F.col("fishing_hours") > 0))
        .select("cell_ll_lat", "cell_ll_lon")
        .distinct()
    )


def read_cell_month(spark: SparkSession) -> DataFrame:
    s = get_settings()
    path = s.gold_dir / "effort_cell_month"
    return spark.read.option("basePath", str(path)).parquet(str(path / "year=*")).select(
        "date",
        F.col("cell_ll_lat").cast("float").alias("cell_ll_lat"),
        F.col("cell_ll_lon").cast("float").alias("cell_ll_lon"),
        "fishing_hours",
        F.col("n_flags").cast("int").alias("n_flags"),
        "top_parent_share",
        "mmsi_present_max",
    )


def build_features(run_id: str, split: Split, max_cells: int = 50_000) -> dict:
    split.check()
    s = get_settings()
    spark = get_spark("features")
    cm = read_cell_month(spark)
    active = active_cells(cm, split.train_end)
    feats = compute_features(cm, active)

    # kelompok sel dari rata-rata fishing_hours periode train (tanpa melihat val/test)
    train_mean = (
        feats.filter(F.year("target_date") <= split.train_end)
        .groupBy("cell_ll_lat", "cell_ll_lon")
        .agg(F.avg("target").alias("cell_mean"))
    )
    q = train_mean.approxQuantile("cell_mean", [0.5, 0.9], 0.001)
    lo, hi = q[0], q[1]
    groups = train_mean.select(
        "cell_ll_lat",
        "cell_ll_lon",
        "cell_mean",
        F.when(F.col("cell_mean") <= lo, "low").when(F.col("cell_mean") <= hi, "mid").otherwise("high").alias("cell_group"),
    )
    keep_n = train_mean.orderBy(F.col("cell_mean").desc()).limit(max_cells)
    keep = keep_n.select("cell_ll_lat", "cell_ll_lon").withColumn("publish_cell", F.lit(True))
    feats = (
        feats.join(groups.drop("cell_mean"), ["cell_ll_lat", "cell_ll_lon"], "left")
        .join(keep, ["cell_ll_lat", "cell_ll_lon"], "left")
        .withColumn("publish_cell", F.coalesce("publish_cell", F.lit(False)))
        .withColumn("target_year", F.year("target_date"))
        .withColumn("cell_group", F.coalesce("cell_group", F.lit("low")))
    )
    out = s.features_dir / run_id
    feats.repartition("target_year").write.mode("overwrite").partitionBy("target_year").parquet(str(out / "data"))

    n_cells = active.count()
    meta = {
        "run_id": run_id,
        "split": asdict(split),
        "n_active_cells": n_cells,
        "cell_group_thresholds": {"low_max": lo, "mid_max": hi},
        "max_publish_cells": max_cells,
        "features": FEATURES,
    }
    (out / "meta.json").write_text(json.dumps(meta, indent=2))
    latest = s.features_dir / "latest.json"
    latest.write_text(json.dumps({"run_id": run_id}))
    return {"run_id": run_id, "status": "built", "n_active_cells": n_cells}


def latest_features_run() -> str:
    return json.loads((get_settings().features_dir / "latest.json").read_text())["run_id"]
