from pyspark.sql import functions as F

from . import db
from .shared.config import get_settings
from .shared.spark import get_spark


def profile(year: int) -> dict:
    s = get_settings()
    spark = get_spark(f"profile-{year}")
    df = spark.read.option("basePath", str(s.silver_dir)).parquet(str(s.silver_dir / f"year={year}"))
    cols = ["date", "cell_ll_lat", "cell_ll_lon", "flag", "geartype", "hours", "fishing_hours", "mmsi_present"]
    agg = df.agg(
        F.count("*").alias("rows"),
        F.sum("hours").alias("hours_sum"),
        F.sum("fishing_hours").alias("fishing_hours_sum"),
        F.min("hours").alias("hours_min"),
        F.max("hours").alias("hours_max"),
        F.avg("hours").alias("hours_avg"),
        F.min("fishing_hours").alias("fishing_hours_min"),
        F.max("fishing_hours").alias("fishing_hours_max"),
        F.avg("fishing_hours").alias("fishing_hours_avg"),
        F.countDistinct("flag").alias("flags"),
        F.countDistinct("geartype").alias("geartypes"),
        F.countDistinct("cell_ll_lat", "cell_ll_lon").alias("cells"),
        *[F.sum(F.col(c).isNull().cast("int")).alias(f"null_{c}") for c in cols],
    ).first()
    per_month = {
        int(r["month"]): r["n"] for r in df.groupBy("month").agg(F.count("*").alias("n")).collect()
    }
    a = agg.asDict()
    result = {
        "rows": a["rows"],
        "rows_per_month": {str(k): per_month[k] for k in sorted(per_month)},
        "nulls": {c: a[f"null_{c}"] or 0 for c in cols},
        "hours": {k: a[f"hours_{k}"] for k in ("sum", "min", "max", "avg")},
        "fishing_hours": {k: a[f"fishing_hours_{k}"] for k in ("sum", "min", "max", "avg")},
        "distinct": {"flags": a["flags"], "geartypes": a["geartypes"], "cells": a["cells"]},
    }
    db.upsert_profile(year, result)
    return {"year": year, "status": "profiled", "rows": result["rows"]}
