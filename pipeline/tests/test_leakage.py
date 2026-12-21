import datetime as dt
import shutil

import pytest

from pipeline.gold import validate_gate_results
from pipeline.train import choose_best_model

pyspark = pytest.importorskip("pyspark")
HAS_JAVA = shutil.which("java") is not None


@pytest.fixture(scope="module")
def spark():
    if not HAS_JAVA:
        pytest.skip("butuh java untuk spark")
    from pyspark.sql import SparkSession

    s = (
        SparkSession.builder.master("local[1]")
        .config("spark.ui.enabled", "false")
        .config("spark.sql.shuffle.partitions", "2")
        .getOrCreate()
    )
    yield s
    s.stop()


def _frame(spark, bump_from=None):
    rows = []
    for cell, (lat, lon) in enumerate([(1.0, 2.0), (3.5, 4.5), (5.0, 6.0)]):
        for i in range(48):
            y, m = 2012 + i // 12, i % 12 + 1
            fh = float((cell + 1) * (i % 5 + 1))
            if bump_from is not None and i >= bump_from:
                fh += 1000.0
            rows.append((dt.date(y, m, 1), lat, lon, fh, 2, 0.5, 3))
    cols = [
        "date",
        "cell_ll_lat",
        "cell_ll_lon",
        "fishing_hours",
        "n_flags",
        "top_parent_share",
        "mmsi_present_max",
    ]
    return spark.createDataFrame(rows, cols).selectExpr(
        "date",
        "cast(cell_ll_lat as float) cell_ll_lat",
        "cast(cell_ll_lon as float) cell_ll_lon",
        "fishing_hours",
        "n_flags",
        "top_parent_share",
        "mmsi_present_max",
    )


def _features(spark, bump_from=None):
    from pipeline.features import compute_features

    cm = _frame(spark, bump_from)
    active = cm.select("cell_ll_lat", "cell_ll_lon").distinct()
    return (
        compute_features(cm, active)
        .toPandas()
        .set_index(["date", "cell_ll_lat", "cell_ll_lon"])
        .sort_index()
    )


def test_features_ignore_future_data(spark):
    from pipeline.features import FEATURES

    base = _features(spark)
    bump = 24  # mengubah data mulai bulan ke-25
    changed = _features(spark, bump_from=bump)
    cutoff = dt.date(2012 + bump // 12, bump % 12 + 1, 1)
    before = base.index.get_level_values("date") < cutoff
    assert before.any()
    a, b = base[before][FEATURES], changed[before][FEATURES]
    assert a.equals(b)


def test_active_cells_and_groups_ignore_future_data(spark):
    from pyspark.sql import functions as F

    from pipeline.features import active_cells, compute_active_and_groups, compute_features

    cm_base = _frame(spark, bump_from=None)
    # tambahkan sel baru dan lonjakan nilai hanya pada tahun > train_end (2014)
    cm_mut = _frame(spark, bump_from=36).unionByName(
        spark.createDataFrame(
            [(dt.date(2015, 6, 1), 9.0, 9.0, 9999.0, 1, 1.0, 1)],
            cm_base.schema,
        )
    )
    a_base = active_cells(cm_base, 2014)
    a_mut = active_cells(cm_mut, 2014)
    assert sorted(a_base.collect()) == sorted(a_mut.collect())

    f_base, lo1, hi1 = compute_active_and_groups(compute_features(cm_base, a_base), 2014, 2)
    f_mut, lo2, hi2 = compute_active_and_groups(compute_features(cm_mut, a_mut), 2014, 2)
    assert lo1 == lo2 and hi1 == hi2

    g1 = (
        f_base.filter(F.col("target_year") <= 2014)
        .select("cell_ll_lat", "cell_ll_lon", "cell_group", "publish_cell")
        .distinct()
        .orderBy("cell_ll_lat", "cell_ll_lon")
        .collect()
    )
    g2 = (
        f_mut.filter(F.col("target_year") <= 2014)
        .select("cell_ll_lat", "cell_ll_lon", "cell_group", "publish_cell")
        .distinct()
        .orderBy("cell_ll_lat", "cell_ll_lon")
        .collect()
    )
    assert g1 == g2


def test_select_best_uses_validation_only():
    def row(model, is_base, split, mae):
        return {
            "model": model,
            "is_baseline": is_base,
            "split": split,
            "scope": "overall",
            "scope_value": "all",
            "mae": mae,
        }

    m1 = [
        row("xgb", False, "val", 2.0),
        row("lr", False, "val", 3.0),
        row("seasonal_naive", True, "val", 2.5),
        row("xgb", False, "test", 5.0),
        row("lr", False, "test", 1.0),
        row("seasonal_naive", True, "test", 2.6),
    ]
    m2 = [
        row("xgb", False, "val", 2.0),
        row("lr", False, "val", 3.0),
        row("seasonal_naive", True, "val", 2.5),
        row("xgb", False, "test", 0.5),
        row("lr", False, "test", 9.0),
        row("seasonal_naive", True, "test", 2.6),
    ]
    d1 = choose_best_model(m1, models_requested=["lr", "xgb"], models_trained=["lr", "xgb"])
    d2 = choose_best_model(m2, models_requested=["lr", "xgb"], models_trained=["lr", "xgb"])
    assert d1["selected_model"] == "xgb"
    assert d2["selected_model"] == "xgb"
    assert d1["ml_beats_baseline_val"] is True
    assert d1["ml_beats_baseline_test"] is False
    assert d2["ml_beats_baseline_test"] is True


def test_quality_gate_rejects_missing_month_or_mismatch():
    full_part = [
        {"year": 2012, "months": list(range(1, 13)), "missing_months": []},
        {"year": 2013, "months": list(range(1, 12)), "missing_months": [12]},
    ]
    pg_ok = {"monthly": (100.0, 200.0), "grid": (100.0, 200.0)}
    _, failed = validate_gate_results(
        full_part, 100.0, 200.0, pg_ok, [2012, 2013], requested_years=[2012, 2013]
    )
    assert "months_complete" in failed

    good_part = [{"year": 2012, "months": list(range(1, 13)), "missing_months": []}]
    pg_bad = {"monthly": (95.0, 200.0), "grid": (100.0, 200.0)}
    _, failed_bad = validate_gate_results(
        good_part, 100.0, 200.0, pg_bad, [2012], requested_years=[2012]
    )
    assert "monthly" in failed_bad
