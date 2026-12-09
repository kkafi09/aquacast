import datetime as dt
import shutil

import pytest

pytest.importorskip("pyspark")
if shutil.which("java") is None:
    pytest.skip("butuh java untuk spark", allow_module_level=True)

from pyspark.sql import SparkSession  # noqa: E402

from pipeline.features import FEATURES, compute_features  # noqa: E402


@pytest.fixture(scope="module")
def spark():
    s = SparkSession.builder.master("local[1]").config("spark.ui.enabled", "false").config(
        "spark.sql.shuffle.partitions", "2"
    ).getOrCreate()
    yield s
    s.stop()


def _frame(spark, bump_from=None):
    rows = []
    for cell, (lat, lon) in enumerate([(1.0, 2.0), (3.5, 4.5)]):
        for i in range(36):
            y, m = 2012 + i // 12, i % 12 + 1
            fh = float((cell + 1) * (i % 5 + 1))
            if bump_from is not None and i >= bump_from:
                fh += 1000.0
            rows.append((dt.date(y, m, 1), lat, lon, fh, 2, 0.5, 3))
    cols = ["date", "cell_ll_lat", "cell_ll_lon", "fishing_hours", "n_flags", "top_parent_share", "mmsi_present_max"]
    return spark.createDataFrame(rows, cols).selectExpr(
        "date", "cast(cell_ll_lat as float) cell_ll_lat", "cast(cell_ll_lon as float) cell_ll_lon",
        "fishing_hours", "n_flags", "top_parent_share", "mmsi_present_max",
    )


def _features(spark, bump_from=None):
    cm = _frame(spark, bump_from)
    active = cm.select("cell_ll_lat", "cell_ll_lon").distinct()
    return compute_features(cm, active).toPandas().set_index(["date", "cell_ll_lat", "cell_ll_lon"]).sort_index()


def test_features_ignore_future_data(spark):
    base = _features(spark)
    bump = 24  # mengubah data mulai bulan ke-25
    changed = _features(spark, bump_from=bump)
    cutoff = dt.date(2012 + bump // 12, bump % 12 + 1, 1)
    before = base.index.get_level_values("date") < cutoff
    assert before.any()
    # baris dengan bulan t sebelum perubahan memakai data sampai t saja, jadi fitur tidak boleh berubah
    a, b = base[before][FEATURES], changed[before][FEATURES]
    assert a.equals(b)
