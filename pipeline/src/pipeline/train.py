import json
import platform
from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.dataset as ds
import xgboost as xgb
from sklearn.linear_model import LinearRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import FunctionTransformer, StandardScaler

from . import db
from .events import emit_event
from .features import BASELINES, FEATURES, LOG_FEATURES, Split
from .features import build_features as _build_features
from .shared.config import get_settings
from .shared.profiling import read_timings, track_stage

SEED = 42
MODELS = ("lr", "xgb")
READ_COLS = [
    "date",
    "target_date",
    "cell_ll_lat",
    "cell_ll_lon",
    "target",
    "cell_group",
    "publish_cell",
    *FEATURES,
]


def _params(run_id: str) -> dict:
    p = get_settings().data_dir / "_runs" / run_id / "train_params.json"
    return json.loads(p.read_text()) if p.exists() else {}


def _train_params(run_id: str) -> dict:
    return _params(run_id)


def write_params(run_id: str, params: dict) -> None:
    d = get_settings().data_dir / "_runs" / run_id
    d.mkdir(parents=True, exist_ok=True)
    (d / "train_params.json").write_text(json.dumps(params, indent=2))


def _split(run_id: str) -> Split:
    p = _params(run_id)
    return Split(**{k: p[k] for k in ("train_end", "val_end", "test_end") if k in p})


def _features_dir(run_id: str) -> Path:
    return get_settings().features_dir / run_id


def _model_dir(run_id: str) -> Path:
    d = get_settings().models_dir / run_id
    d.mkdir(parents=True, exist_ok=True)
    return d


def build_features(run_id: str, *, job_id: str | None = None) -> dict:
    p = _params(run_id)
    return _build_features(
        run_id,
        _split(run_id),
        int(p.get("max_publish_cells", 20_000)),
        job_id=job_id or p.get("job_id"),
    )


def _dataset(run_id: str):
    return ds.dataset(str(_features_dir(run_id) / "data"), format="parquet", partitioning="hive")


def _log(x):
    return np.log1p(np.clip(x, 0, None))


def sample_train(run_id: str, split: Split, sample_rows: int) -> pd.DataFrame:
    """sampel acak merata dari target tahun <= train_end, dibaca per batch agar hemat memori."""
    d = _dataset(run_id)
    flt = ds.field("target_year") <= split.train_end
    total = d.count_rows(filter=flt)
    frac = min(1.0, sample_rows / max(total, 1))
    rng = np.random.default_rng(SEED)
    parts = []
    for b in d.to_batches(columns=[*READ_COLS, "target_year"], filter=flt, batch_size=500_000):
        df = b.to_pandas()
        df = df[df["target"].notna()]
        if frac < 1.0:
            df = df[rng.random(len(df)) < frac]
        parts.append(df)
    return pd.concat(parts, ignore_index=True)


_LOG_IDX = [FEATURES.index(c) for c in LOG_FEATURES]


def _log_features(X):
    X = np.array(X, dtype=np.float64, copy=True)
    X[:, _LOG_IDX] = np.log1p(np.clip(X[:, _LOG_IDX], 0, None))
    return X


def _lr_pipeline():
    return make_pipeline(
        FunctionTransformer(_log_features, validate=False),
        StandardScaler(),
        LinearRegression(),
    )


def _apply_thread_limits() -> int:
    # batasi thread pyarrow agar host 6 cpu tidak jenuh
    n = max(1, get_settings().ml_threads)
    pa.set_cpu_count(n)
    pa.set_io_thread_count(n)
    return n


def _xgb(params: dict, n_jobs: int | None = None):
    jobs = max(1, get_settings().ml_threads if n_jobs is None else n_jobs)
    return xgb.XGBRegressor(
        tree_method="hist", n_jobs=jobs, random_state=SEED, objective="reg:squarederror", **params
    )


def _cv_xgb(df: pd.DataFrame, grid: list[dict]) -> tuple[dict, list[dict]]:
    """expanding-window cv menurut tahun target pada sampel train."""
    years = sorted(df["target_year"].unique())
    folds = []
    for i in range(max(1, len(years) - 3), len(years)):
        if i == 0:
            continue
        folds.append((years[:i], years[i]))
    if not folds:
        return grid[0], []
    results = []
    for params in grid:
        errs = []
        for tr_years, va_year in folds:
            tr = df[df["target_year"].isin(tr_years)]
            va = df[df["target_year"] == va_year]
            m = _xgb(params)
            m.fit(tr[FEATURES].to_numpy(), _log(tr["target"].to_numpy()))
            pred = m.predict(va[FEATURES].to_numpy())
            errs.append(float(np.mean(np.abs(pred - _log(va["target"].to_numpy())))))
        results.append({"params": params, "cv_mae_log": float(np.mean(errs)), "folds": len(folds)})
    best = min(results, key=lambda r: r["cv_mae_log"])
    return best["params"], results


def train_model(run_id: str, model: str, *, job_id: str | None = None) -> dict:
    if model not in MODELS:
        raise ValueError(f"model tidak dikenal: {model}")
    _apply_thread_limits()
    p = _params(run_id)
    emit_event(
        job_id or p.get("job_id"),
        "prediksi",
        "running",
        completed_steps=2,
        total_steps=4,
        message=f"Melatih model {model}",
        ml_only=True,
    )
    split = _split(run_id)
    with track_stage(run_id, f"train_{model}") as timing:
        df = sample_train(run_id, split, int(p.get("sample_rows", 5_000_000)))
        X, y = df[FEATURES].to_numpy(), _log(df["target"].to_numpy())
        out = _model_dir(run_id)
        info: dict = {"model": model, "train_rows": len(df)}
        if model == "lr":
            m = _lr_pipeline().fit(X, y)
            joblib.dump(m, out / "model_lr.joblib")
            coef = m[-1].coef_
            info["importance"] = [
                {"feature": f, "importance": float(c), "method": "coef"}
                for f, c in zip(FEATURES, coef, strict=True)
            ]
        else:
            grid = [
                {"n_estimators": 300, "max_depth": 6, "learning_rate": 0.1, "subsample": 0.8},
                {"n_estimators": 300, "max_depth": 8, "learning_rate": 0.1, "subsample": 0.8},
            ]
            best, cv = _cv_xgb(df, grid)
            m = _xgb(best).fit(X, y)
            m.save_model(str(out / "model_xgb.json"))
            gain = m.get_booster().get_score(importance_type="gain")
            info["params"], info["cv"] = best, cv
            info["importance"] = [
                {"feature": f, "importance": float(gain.get(f"f{i}", 0.0)), "method": "gain"}
                for i, f in enumerate(FEATURES)
            ]
        (out / f"train_{model}.json").write_text(json.dumps(info, indent=2))
        timing["train_rows"] = len(df)
    return {"run_id": run_id, "model": model, "train_rows": len(df)}


def _load_models(run_id: str) -> dict:
    out = _model_dir(run_id)
    models = {}
    if (out / "model_lr.joblib").exists():
        models["lr"] = joblib.load(out / "model_lr.joblib")
    if (out / "model_xgb.json").exists():
        m = xgb.XGBRegressor()
        m.load_model(str(out / "model_xgb.json"))
        m.set_params(n_jobs=max(1, get_settings().ml_threads))
        models["xgb"] = m
    return models


def _predict(models: dict, df: pd.DataFrame) -> dict[str, np.ndarray]:
    X = df[FEATURES].to_numpy()
    preds = {n: np.expm1(m.predict(X)).clip(min=0) for n, m in models.items()}
    for n, col in BASELINES.items():
        preds[n] = df[col].to_numpy(dtype=np.float64)
    return preds


_ACC_COLS = ["n", "ae", "se", "y", "y2", "lae", "lse", "ly", "ly2"]


class Acc:
    """akumulator n, sum |e|, sum e^2, sum y, sum y^2 pada skala asli dan log."""

    def __init__(self):
        self.v = np.zeros(11)

    def add_sums(self, row):
        self.v[:9] += row

    def metrics(self) -> dict:
        n, sa, se, sy, sy2, la, le2, ly, ly2 = self.v[:9]
        if n == 0:
            return {"n": 0}
        sst, lsst = sy2 - sy**2 / n, ly2 - ly**2 / n
        return {
            "n": int(n),
            "mae": sa / n,
            "rmse": float(np.sqrt(se / n)),
            "r2": float(1 - se / sst) if sst > 0 else None,
            "mae_log": la / n,
            "rmse_log": float(np.sqrt(le2 / n)),
            "r2_log": float(1 - le2 / lsst) if lsst > 0 else None,
        }


def _reservoir_sample(d, flt, max_rows: int = 100_000, batch_size: int = 300_000) -> pd.DataFrame:
    """sampel acak bertahap tanpa memuat seluruh split test ke memori."""
    rng = np.random.default_rng(SEED)
    total = d.count_rows(filter=flt)
    if total == 0:
        return pd.DataFrame()
    # oversampling sedikit lalu potong tepat ke max_rows agar memori tetap rendah
    frac = min(1.0, (max_rows * 1.15) / max(total, 1))
    parts = []
    for b in d.to_batches(columns=[*READ_COLS, "target_year"], filter=flt, batch_size=batch_size):
        df = b.to_pandas()
        df = df[df["target"].notna()]
        if df.empty:
            continue
        if frac < 1.0:
            df = df[rng.random(len(df)) < frac]
        if not df.empty:
            parts.append(df)
    if not parts:
        return pd.DataFrame()
    merged = pd.concat(parts, ignore_index=True)
    if len(merged) > max_rows:
        merged = merged.sample(max_rows, random_state=SEED)
    return merged


def evaluate(run_id: str, *, job_id: str | None = None) -> dict:
    _apply_thread_limits()
    p = _params(run_id)
    emit_event(
        job_id or p.get("job_id"),
        "prediksi",
        "running",
        completed_steps=3,
        total_steps=4,
        message="Mengevaluasi model, bias, dan importansi fitur",
        ml_only=True,
    )
    split = _split(run_id)
    models = _load_models(run_id)
    if not models:
        raise RuntimeError("tidak ada model terlatih")
    d = _dataset(run_id)
    names = [*models.keys(), *BASELINES.keys()]
    acc: dict = defaultdict(Acc)
    series: dict = defaultdict(lambda: np.zeros(3))
    # akumulator residu: [n, sum_y, sum_p, count_under, sum_log_err, max_p]
    res_acc: dict = defaultdict(lambda: [0.0, 0.0, 0.0, 0.0, 0.0, 0.0])
    err_samples: dict[tuple[str, str, str], list[np.ndarray]] = defaultdict(list)
    rng = np.random.default_rng(SEED)

    with track_stage(run_id, "evaluate"):
        flt = ds.field("target_year") > split.train_end
        for b in d.to_batches(columns=[*READ_COLS, "target_year"], filter=flt, batch_size=500_000):
            df = b.to_pandas()
            df = df[df["target"].notna()]
            if df.empty:
                continue
            preds = _predict(models, df)
            y = df["target"].to_numpy(dtype=np.float64)
            ly = _log(y)
            base = pd.DataFrame(
                {
                    "split": df["target_year"].map(split.label).to_numpy(),
                    "year": df["target_year"].to_numpy(),
                    "grp": df["cell_group"].to_numpy(),
                    "month": df["target_date"].astype(str).to_numpy(),
                    "n": 1.0,
                    "y": y,
                    "y2": y * y,
                    "ly": ly,
                    "ly2": ly * ly,
                }
            )
            for n in names:
                pr = preds[n]
                e, le = pr - y, _log(pr) - ly
                abs_e = np.abs(e)
                under = (pr < y).astype(np.float64)
                g = base.assign(
                    ae=abs_e, se=e * e, lae=np.abs(le), lse=le * le, p=pr, under=under, le=le
                )
                for scope, keys in (
                    ("all", ["split"]),
                    ("year", ["split", "year"]),
                    ("cell_group", ["split", "grp"]),
                ):
                    agg = g.groupby(keys, observed=True)[_ACC_COLS].sum()
                    for idx, row in agg.iterrows():
                        idx = idx if isinstance(idx, tuple) else (idx,)
                        sv = (
                            "all"
                            if scope == "all"
                            else str(int(idx[1]) if scope == "year" else idx[1])
                        )
                        key = (n, idx[0], "overall" if scope == "all" else scope, sv)
                        acc[key].add_sums(row.to_numpy())

                r_grp = g.groupby(["split", "grp"], observed=True).agg(
                    n=("n", "sum"),
                    sy=("y", "sum"),
                    sp=("p", "sum"),
                    under=("under", "sum"),
                    sle=("le", "sum"),
                    mp=("p", "max"),
                )
                for (sp_, gr), row in r_grp.iterrows():
                    vals = [
                        float(row["n"]),
                        float(row["sy"]),
                        float(row["sp"]),
                        float(row["under"]),
                        float(row["sle"]),
                        float(row["mp"]),
                    ]
                    for rk in ((n, str(sp_), str(gr)), (n, str(sp_), "all")):
                        cur = res_acc[rk]
                        for i in range(5):
                            cur[i] += vals[i]
                        cur[5] = max(cur[5], vals[5])

                # simpan sampel kecil galat absolut per split/model untuk estimasi p99
                for sp_val in g["split"].unique():
                    mask = (g["split"] == sp_val).to_numpy()
                    chunk = abs_e[mask]
                    if len(chunk) > 2000:
                        chunk = chunk[rng.choice(len(chunk), size=2000, replace=False)]
                    err_samples[(n, str(sp_val), "all")].append(chunk)

                sm = g.groupby(["month", "grp", "split"], observed=True)[["n", "y", "p"]].sum()
                for (mo, gr, sp_), row in sm.iterrows():
                    v = row.to_numpy()
                    series[(n, mo, str(gr), sp_)] += v
                    series[(n, mo, "all", sp_)] += v

        metrics = [
            {
                "model": n,
                "is_baseline": n in BASELINES,
                "split": s_,
                "scope": scope,
                "scope_value": sv,
                **a.metrics(),
            }
            for (n, s_, scope, sv), a in acc.items()
        ]
        ser = [
            {
                "model": n,
                "month": mo,
                "cell_group": g,
                "split": s_,
                "n_cells": int(v[0]),
                "actual": float(v[1]),
                "predicted": float(v[2]),
            }
            for (n, mo, g, s_), v in series.items()
        ]

        monthly_mae: dict[tuple[str, str, str], list[float]] = defaultdict(list)
        for (n, _mo, g, s_), v in series.items():
            monthly_mae[(n, s_, g)].append(abs(float(v[2]) - float(v[1])))

        residuals = []
        for (n, s_, g), vals in sorted(res_acc.items()):
            cnt, sy, sp_sum, under_cnt, sle, mp = vals
            if cnt <= 0:
                continue
            es = err_samples.get((n, s_, g))
            p99_abs = float(np.quantile(np.concatenate(es), 0.99)) if es else None
            mt_list = monthly_mae.get((n, s_, g), [])
            residuals.append(
                {
                    "model": n,
                    "is_baseline": n in BASELINES,
                    "split": s_,
                    "cell_group": g,
                    "n": int(cnt),
                    "sum_actual": sy,
                    "sum_predicted": sp_sum,
                    "bias_pct": (100.0 * (sp_sum / sy - 1.0)) if sy > 0 else None,
                    "monthly_total_mae": float(np.mean(mt_list)) if mt_list else None,
                    "underprediction_share": under_cnt / cnt,
                    "mean_log_error": sle / cnt,
                    "max_predicted": mp,
                    "p99_abs_error": p99_abs,
                }
            )

        out = _model_dir(run_id)
        (out / "metrics.json").write_text(json.dumps(metrics, indent=2))
        (out / "residuals.json").write_text(json.dumps(residuals, indent=2))
        pd.DataFrame(ser).to_parquet(out / "series.parquet")
        imp = _importance(run_id, models, d, split)
        (out / "importance.json").write_text(json.dumps(imp, indent=2))
    return {
        "run_id": run_id,
        "models_evaluated": sorted(models.keys()),
        "metrics": len(metrics),
        "series": len(ser),
        "residuals": len(residuals),
    }


def _importance(run_id: str, models: dict, d, split: Split) -> list[dict]:
    out = []
    for n in models:
        info = json.loads((_model_dir(run_id) / f"train_{n}.json").read_text())
        out += [{"model": n, **r} for r in info["importance"]]
    # reservoir sampling per batch agar tidak memuat seluruh test ke memori
    flt = (ds.field("target_year") > split.val_end) & (ds.field("target_year") <= split.test_end)
    sample = _reservoir_sample(d, flt, max_rows=100_000, batch_size=300_000)
    if sample.empty:
        return out
    y = _log(sample["target"].to_numpy(dtype=np.float64))
    rng = np.random.default_rng(SEED)
    for n, m in models.items():
        base_X = sample[FEATURES].to_numpy()
        base = float(np.mean(np.abs(m.predict(base_X) - y)))
        for f in FEATURES:
            s2 = sample[FEATURES].copy()
            s2[f] = rng.permutation(s2[f].to_numpy())
            err = float(np.mean(np.abs(m.predict(s2.to_numpy()) - y)))
            out.append(
                {"model": n, "feature": f, "importance": err - base, "method": "permutation"}
            )
    return out


def choose_best_model(
    metrics: list[dict],
    *,
    models_requested: list[str] | None = None,
    models_trained: list[str] | None = None,
) -> dict:
    """pilih model ML terbaik dari validasi saja; laporkan baseline terbaik terpisah."""
    cands = [
        m
        for m in metrics
        if not m["is_baseline"]
        and m["split"] == "val"
        and m["scope"] == "overall"
        and m.get("mae") is not None
    ]
    if not cands:
        raise RuntimeError("tidak ada metrik validation untuk memilih model")
    best = min(cands, key=lambda m: m["mae"])

    def _lookup(model_name: str, split_name: str) -> float | None:
        for m in metrics:
            if (
                m["model"] == model_name
                and m["split"] == split_name
                and m["scope"] == "overall"
            ):
                return m.get("mae")
        return None

    base_val = [
        m
        for m in metrics
        if m["is_baseline"]
        and m["split"] == "val"
        and m["scope"] == "overall"
        and m.get("mae") is not None
    ]
    best_base = min(base_val, key=lambda m: m["mae"]) if base_val else None
    sel_test = _lookup(best["model"], "test")
    base_test = _lookup(best_base["model"], "test") if best_base else None
    req = list(models_requested or sorted({m["model"] for m in metrics if not m["is_baseline"]}))
    trained = list(models_trained or sorted({m["model"] for m in metrics if not m["is_baseline"]}))
    failed = [m for m in req if m not in trained]

    return {
        "selected_model": best["model"],
        "selection_metric": "val mae (overall, skala asli)",
        "val_mae": best["mae"],
        "test_mae": sel_test,
        "models_requested": req,
        "models_trained": trained,
        "models_failed": failed,
        "best_baseline": (
            {
                "model": best_base["model"],
                "val_mae": best_base["mae"],
                "test_mae": base_test,
            }
            if best_base
            else None
        ),
        "ml_beats_baseline_val": (best["mae"] < best_base["mae"]) if best_base else None,
        "ml_beats_baseline_test": (
            (sel_test < base_test) if (sel_test is not None and base_test is not None) else None
        ),
    }


def select_best(run_id: str) -> dict:
    out = _model_dir(run_id)
    metrics = json.loads((out / "metrics.json").read_text())
    res_path = out / "residuals.json"
    residuals = json.loads(res_path.read_text()) if res_path.exists() else []
    params = _params(run_id)
    trained = sorted(_load_models(run_id).keys())
    requested = list(params.get("models") or trained)
    decision = choose_best_model(metrics, models_requested=requested, models_trained=trained)
    meta = json.loads((_features_dir(run_id) / "meta.json").read_text())
    diagnostics = [r for r in residuals if r.get("cell_group") == "all"]
    cfg = {
        "run_id": run_id,
        "selected_model": decision["selected_model"],
        "selection_metric": decision["selection_metric"],
        "models_requested": decision["models_requested"],
        "models_trained": decision["models_trained"],
        "models_failed": decision["models_failed"],
        "best_baseline": decision["best_baseline"],
        "ml_beats_baseline_val": decision["ml_beats_baseline_val"],
        "ml_beats_baseline_test": decision["ml_beats_baseline_test"],
        "split": json.loads(json.dumps(_split(run_id).__dict__)),
        "params": params,
        "seed": SEED,
        "created_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "python": platform.python_version(),
        "libraries": {
            "xgboost": xgb.__version__,
            "numpy": np.__version__,
            "pandas": pd.__version__,
        },
        "meta": meta,
        "diagnostics": diagnostics,
        "timings": read_timings(run_id),
    }
    (out / "config.json").write_text(json.dumps(cfg, indent=2))
    return {
        "run_id": run_id,
        "selected_model": decision["selected_model"],
        "val_mae": decision["val_mae"],
        "best_baseline": decision["best_baseline"],
        "models_failed": decision["models_failed"],
    }


def _cell_rows(run_id: str, model_name: str, models: dict, split: Split):
    d = _dataset(run_id)
    flt = ds.field("publish_cell") == True  # noqa: E712
    for b in d.to_batches(
        columns=[*READ_COLS, "target_year"],
        filter=flt & (ds.field("target_year") > split.val_end),
        batch_size=300_000,
    ):
        df = b.to_pandas()
        if df.empty:
            continue
        pr = _predict({model_name: models[model_name]}, df)[model_name]
        sp = df["target_year"].map(split.label).to_numpy()
        is_fc = df["target"].isna().to_numpy()
        label = np.where(is_fc, "forecast", np.where(sp == "extra", "extra", "test"))
        for t, la, lo, tg, pv, lb in zip(
            df["target_date"].astype(str),
            df["cell_ll_lat"],
            df["cell_ll_lon"],
            df["target"],
            pr,
            label,
            strict=True,
        ):
            yield (t, float(la), float(lo), lb, None if tg != tg else float(tg), float(pv))


def publish(
    run_id: str,
    *,
    source_gold_version: int | None = None,
    job_id: str | None = None,
) -> dict:
    _apply_thread_limits()
    p = _params(run_id)
    jid = job_id or p.get("job_id")
    out = _model_dir(run_id)
    cfg = json.loads((out / "config.json").read_text())
    split = _split(run_id)
    models = _load_models(run_id)
    selected = cfg["selected_model"]
    manifest = get_settings().raw_dir / "manifest.json"
    version = (
        json.loads(manifest.read_text()).get("record", {}).get("version")
        if manifest.exists()
        else None
    )
    expected_sgv = source_gold_version or cfg.get("meta", {}).get("source_gold_version")
    expected_sgr = cfg.get("meta", {}).get("source_gold_run_id")

    with db.publish_lock(), track_stage(run_id, "publish_predictions"):
        live_gold = db.latest_version("gold")
        if expected_sgv and live_gold and int(live_gold["id"]) != int(expected_sgv):
            msg = (
                f"versi gold berubah ({live_gold['id']} != {expected_sgv}); "
                "batalkan publikasi prediksi usang"
            )
            emit_event(jid, "prediksi", "failed", message=msg, ml_only=True)
            raise RuntimeError(msg)

        db.create_schema("ml", "ml_next", drop_existing=True)
        db.execute(
            "insert into ml_next.model_runs "
            "(run_id, selected_model, is_current, source_version, split, config) "
            "values (%s,%s,true,%s,%s::jsonb,%s::jsonb)",
            (run_id, selected, version, json.dumps(cfg["split"]), json.dumps(cfg, default=str)),
        )
        metrics = json.loads((out / "metrics.json").read_text())
        cols = [
            "run_id",
            "model",
            "is_baseline",
            "split",
            "scope",
            "scope_value",
            "n",
            "mae",
            "rmse",
            "r2",
            "mae_log",
            "rmse_log",
            "r2_log",
        ]
        db.copy_rows(
            "ml_next",
            "model_metrics",
            cols,
            ((run_id, *[m.get(c) for c in cols[1:]]) for m in metrics),
        )
        imp = json.loads((out / "importance.json").read_text())
        db.copy_rows(
            "ml_next",
            "feature_importance",
            ["run_id", "model", "feature", "importance", "method"],
            ((run_id, r["model"], r["feature"], r["importance"], r["method"]) for r in imp),
        )
        ser = pd.read_parquet(out / "series.parquet")
        db.copy_rows(
            "ml_next",
            "predictions_series",
            ["run_id", "model", "month", "cell_group", "split", "n_cells", "actual", "predicted"],
            (
                (
                    run_id,
                    r.model,
                    r.month,
                    r.cell_group,
                    r.split,
                    int(r.n_cells),
                    r.actual,
                    r.predicted,
                )
                for r in ser.itertuples()
            ),
        )
        n_cells = db.copy_rows(
            "ml_next",
            "predictions_cell",
            ["run_id", "month", "cell_lat", "cell_lon", "split", "actual", "predicted"],
            (
                (run_id, t, la, lo, sp, a, pr)
                for t, la, lo, sp, a, pr in _cell_rows(run_id, selected, models, split)
            ),
        )
        db.add_indexes("ml", "ml_next")
        version_id = db.swap_schema(
            "ml",
            "ml_next",
            "ml",
            run_id,
            source_gold_version=expected_sgv,
            source_gold_run_id=expected_sgr,
            job_id=jid,
        )
    emit_event(
        jid,
        "prediksi",
        "succeeded",
        completed_steps=4,
        total_steps=4,
        message=f"Prediksi model {selected} terbit",
        detail={"ml_version": version_id, "source_gold_version": expected_sgv},
        ml_only=True,
    )
    return {
        "run_id": run_id,
        "selected_model": selected,
        "predictions_cell_rows": n_cells,
        "data_version": version_id,
        "source_gold_version": expected_sgv,
    }
