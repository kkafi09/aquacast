"""seed small synthetic data into a dev database (gold, ml, ops must already exist).

usage: uv run python scripts/seed_dev.py [--bump]
env: SEED_DATABASE_URL (superuser dsn). --bump only inserts a new ops.data_version row.
"""

import json
import math
import os
import random
import statistics
import sys
from datetime import date

import psycopg

DSN = os.environ.get(
    "SEED_DATABASE_URL",
    "postgresql://postgres:change-me@localhost:5433/mancing_api_dev",
)
YEARS = [2012, 2013, 2014, 2015, 2016, 2023, 2024]
FLAGS = [
    ("CHN", "CHN", 5.0),
    ("TWN", "TWN", 3.0),
    ("JPN", "JPN", 2.5),
    ("KOR", "KOR", 2.0),
    ("ESP", "ESP", 2.0),
    ("USA", "USA", 1.5),
    ("NOR", "NOR", 1.0),
    ("RUS", "RUS", 1.2),
    ("IDN", "IDN", 1.4),
    ("UNKNOWN", "UNKNOWN", 1.0),
    ("UNKNOWN-CHN", "UNKNOWN", 0.4),
]
GEARS = [
    ("tuna_purse_seines", "purse_seines", 2.0),
    ("purse_seines", "seiners", 1.5),
    ("trawlers", "trawlers", 3.0),
    ("drifting_longlines", "longlines", 2.5),
    ("set_longlines", "longlines", 0.8),
    ("fishing", "fishing", 1.0),
]
FEATURES = [
    "lag_1",
    "lag_12",
    "roll_mean_3",
    "month_sin",
    "month_cos",
    "lat",
    "lon",
    "n_flags",
]


def months(years):
    return [(y, m) for y in years for m in range(1, 13)]


def seed_gold(cur, rng):
    rows = []
    for y, m in months(YEARS):
        season = 1 + 0.35 * math.sin((m - 3) / 12 * 2 * math.pi)
        growth = 1 + 0.08 * (y - 2012 if y < 2020 else y - 2012 - 3)
        for flag, group, fw in FLAGS:
            for gear, parent, gw in GEARS:
                if rng.random() < 0.35:
                    continue
                hours = 1000 * fw * gw * season * growth * rng.uniform(0.8, 1.2)
                ratio = rng.uniform(0.25, 0.6)
                fh = hours * ratio
                rows.append(
                    (
                        date(y, m, 1),
                        y,
                        m,
                        flag,
                        group,
                        gear,
                        parent,
                        hours,
                        fh,
                        rng.randint(5, 300),
                        ratio,
                    )
                )
    cur.executemany(
        "INSERT INTO gold.effort_monthly VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
        rows,
    )

    yearly = {}
    totals = {}
    for _d, y, m, flag, group, _g, _p, h, fh, mm, _r in rows:
        a = yearly.setdefault((y, flag, group), [0.0, 0.0, 0, set()])
        a[0] += h
        a[1] += fh
        a[2] = max(a[2], mm)
        a[3].add(_g)
        t = totals.setdefault((y, m), [0.0, 0.0])
        t[0] += h
        t[1] += fh
    cur.executemany(
        "INSERT INTO gold.effort_flag_yearly VALUES (%s,%s,%s,%s,%s,%s,%s)",
        [(y, f, g, v[0], v[1], v[2], len(v[3])) for (y, f, g), v in yearly.items()],
    )
    cur.executemany(
        "INSERT INTO gold.seasonality_monthly VALUES (%s,%s,%s,%s)",
        [(y, m, v[0], v[1]) for (y, m), v in totals.items()],
    )

    by_month = {}
    for (_y, m), v in totals.items():
        by_month.setdefault(m, []).append(v[1])
    anomalies = []
    for (y, m), v in sorted(totals.items()):
        vals = by_month[m]
        base = statistics.mean(vals)
        sd = statistics.pstdev(vals)
        z = (v[1] - base) / sd if sd > 0 else None
        anomalies.append((date(y, m, 1), y, m, v[1], base, z, z is not None and abs(z) > 1.5))
    cur.executemany("INSERT INTO gold.anomaly_monthly VALUES (%s,%s,%s,%s,%s,%s,%s)", anomalies)

    cells = [(lat, lon) for lat in range(-20, 30) for lon in range(90, 140)]
    cells = rng.sample(cells, 320)
    grid = []
    for y in YEARS:
        for lat, lon in cells:
            for gear, parent, gw in rng.sample(GEARS, 2):
                hours = rng.expovariate(1 / 800) * gw
                grid.append(
                    (
                        y,
                        lat,
                        lon,
                        gear,
                        parent,
                        hours,
                        hours * rng.uniform(0.2, 0.6),
                        rng.randint(1, 40),
                    )
                )
    cur.executemany("INSERT INTO gold.effort_grid VALUES (%s,%s,%s,%s,%s,%s,%s,%s)", grid)


def seed_ml(cur, rng):
    models = [
        ("naive", True),
        ("seasonal_naive", True),
        ("moving_avg_3", True),
        ("linear_regression", False),
        ("xgboost", False),
    ]
    for run_id, current in (("run-old", False), ("run-2024-12", True)):
        cur.execute(
            "INSERT INTO ml.model_runs"
            " (run_id, selected_model, is_current, source_version, split, config)"
            " VALUES (%s,%s,%s,%s,%s,%s)",
            (
                run_id,
                "xgboost",
                current,
                "v2024-12",
                json.dumps(
                    {
                        "train": "2012-2020",
                        "val": "2021-2022",
                        "test": "2023",
                        "extra": "2024",
                    }
                ),
                json.dumps({"xgboost": {"max_depth": 6, "n_estimators": 300}}),
            ),
        )
    run = "run-2024-12"

    metrics = []
    for i, (model, base) in enumerate(models):
        quality = 1.0 + (0.25 if base else 0) - 0.08 * i
        for split in ("val", "test"):
            scopes = [("overall", "all", 90000)]
            scopes += [
                ("year", y, 30000) for y in (("2021", "2022") if split == "val" else ("2023",))
            ]
            scopes += [("cell_group", g, 30000) for g in ("low", "mid", "high")]
            for scope, value, n in scopes:
                mae = 20 * quality * rng.uniform(0.9, 1.1)
                rmse = mae * rng.uniform(2.0, 3.0)
                metrics.append(
                    (
                        run,
                        model,
                        base,
                        split,
                        scope,
                        value,
                        n,
                        mae,
                        rmse,
                        rng.uniform(0.2, 0.7) / quality,
                        mae / 30,
                        rmse / 30,
                        rng.uniform(0.3, 0.8) / quality,
                    )
                )
    cur.executemany(
        "INSERT INTO ml.model_metrics VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
        metrics,
    )

    imp = []
    for method, model in (
        ("gain", "xgboost"),
        ("permutation", "xgboost"),
        ("coef", "linear_regression"),
    ):
        for f in FEATURES:
            imp.append((run, model, f, rng.random(), method))
    cur.executemany("INSERT INTO ml.feature_importance VALUES (%s,%s,%s,%s,%s)", imp)

    series = []
    span = [(2022, m) for m in range(7, 13)] + months([2023, 2024])
    for group, scale in (("all", 1.0), ("low", 0.05), ("mid", 0.25), ("high", 0.7)):
        for y, m in span:
            split = "val" if y == 2022 else "test" if y == 2023 else "extra"
            actual = (
                400000
                * scale
                * (1 + 0.3 * math.sin((m - 3) / 12 * 2 * math.pi))
                * rng.uniform(0.95, 1.05)
            )
            for i, (model, _base) in enumerate(models):
                err = 0.12 + 0.06 * (3 - min(i, 3)) if i < 4 else 0.05
                series.append(
                    (
                        run,
                        model,
                        date(y, m, 1),
                        group,
                        split,
                        int(9000 * max(scale, 0.1)),
                        actual,
                        actual * (1 + rng.uniform(-err, err)),
                    )
                )
    cur.executemany("INSERT INTO ml.predictions_series VALUES (%s,%s,%s,%s,%s,%s,%s,%s)", series)

    cells = []
    plan = [(date(2023, m, 1), "test") for m in (1, 2, 3)] + [
        (date(2024, 12, 1), "extra"),
        (date(2025, 1, 1), "forecast"),
    ]
    for month, split in plan:
        for i in range(20):
            for j in range(20):
                lat = round(i * 0.1 + 1.0, 1)
                lon = round(j * 0.1 + 100.0, 1)
                actual = max(0.0, rng.gauss(30, 25)) if rng.random() > 0.4 else 0.0
                pred = max(0.0, actual * rng.uniform(0.6, 1.4) + rng.gauss(0, 4))
                cells.append(
                    (
                        run,
                        month,
                        lat,
                        lon,
                        split,
                        None if split == "forecast" else actual,
                        pred,
                    )
                )
    cur.executemany("INSERT INTO ml.predictions_cell VALUES (%s,%s,%s,%s,%s,%s,%s)", cells)


def seed_ops(cur):
    run = "run-2024-12"
    for kind in ("gold", "ml"):
        cur.execute("INSERT INTO ops.data_version (kind, run_id) VALUES (%s,%s)", (kind, run))
    for y in YEARS:
        cur.execute(
            "INSERT INTO ops.quality_report VALUES (%s,%s,%s,%s,%s,%s,%s)",
            (
                run,
                y,
                "ok",
                1_000_000,
                999_000,
                1_000,
                json.dumps(
                    {
                        "null_keys": 0,
                        "negative_values": 0,
                        "fishing_gt_hours": 12,
                        "bad_coords": 0,
                        "duplicates": 0,
                    }
                ),
            ),
        )
    cur.execute(
        "INSERT INTO ops.run_summary"
        " (run_id, years_ok, years_failed, source_version, reconciliation)"
        " VALUES (%s,%s,%s,%s,%s)",
        (
            run,
            YEARS,
            [],
            "v2024-12",
            json.dumps({"silver_fishing_hours": 1.0e9, "gold_fishing_hours": 1.0e9, "diff": 0}),
        ),
    )


def main():
    with psycopg.connect(DSN, autocommit=False) as conn, conn.cursor() as cur:
        if "--bump" in sys.argv:
            cur.execute("INSERT INTO ops.data_version (kind, run_id) VALUES ('gold', 'run-bump')")
            conn.commit()
            return
        cur.execute(
            "TRUNCATE gold.effort_monthly, gold.effort_grid, gold.effort_flag_yearly,"
            " gold.seasonality_monthly, gold.anomaly_monthly, ml.model_runs, ml.model_metrics,"
            " ml.feature_importance, ml.predictions_series, ml.predictions_cell,"
            " ops.data_version, ops.quality_report, ops.run_summary RESTART IDENTITY"
        )
        rng = random.Random(42)
        seed_gold(cur, rng)
        seed_ml(cur, rng)
        seed_ops(cur)
        conn.commit()


if __name__ == "__main__":
    main()
