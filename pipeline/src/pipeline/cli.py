import argparse
import json
from datetime import UTC, datetime
from pathlib import Path


def _run_id() -> str:
    return datetime.now(UTC).strftime("%Y%m%dT%H%M%S")


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(prog="pipeline")
    sub = p.add_subparsers(dest="cmd", required=True)

    def add(name, year=False, run=True, force=False, extra=None):
        sp = sub.add_parser(name)
        if year:
            sp.add_argument("--year", type=int, required=True)
        if run:
            sp.add_argument("--run-id", default=None)
        if force:
            sp.add_argument("--force", action="store_true")
        for a in extra or []:
            sp.add_argument(*a[0], **a[1])
        return sp

    add("db-init", run=False)
    add(
        "ingest",
        year=True,
        force=True,
        extra=[
            (["--source"], {"default": "zenodo", "choices": ["zenodo", "upload"]}),
            (["--job-id"], {"default": None}),
            (["--workspace-dir"], {"default": None}),
        ],
    )
    add(
        "silver",
        year=True,
        force=True,
        extra=[
            (["--job-id"], {"default": None}),
            (["--workspace-dir"], {"default": None}),
        ],
    )
    add("profile", year=True, run=False)
    add("cleanup-raw", year=True, run=False, extra=[(["--workspace-dir"], {"default": None})])
    add(
        "build-gold",
        extra=[
            (["--years"], {"type": int, "nargs": "*", "default": None}),
            (["--workspace-dir"], {"default": None}),
            (["--non-strict"], {"action": "store_true"}),
        ],
    )
    add(
        "quality-gate",
        extra=[
            (["--years"], {"type": int, "nargs": "*", "default": None}),
            (["--non-strict"], {"action": "store_true"}),
        ],
    )
    add(
        "swap-gold",
        extra=[
            (["--years"], {"type": int, "nargs": "*", "default": None}),
            (["--workspace-dir"], {"default": None}),
        ],
    )
    add(
        "report",
        extra=[
            (["--years"], {"type": int, "nargs": "+", "required": True}),
            (["--lenient"], {"action": "store_true"}),
            (["--published"], {"action": "store_true"}),
        ],
    )
    add("stats")
    add(
        "params",
        extra=[
            (["--models"], {"nargs": "+", "default": ["lr", "xgb"]}),
            (["--train-end"], {"type": int, "default": 2020}),
            (["--val-end"], {"type": int, "default": 2022}),
            (["--test-end"], {"type": int, "default": 2023}),
            (["--sample-rows"], {"type": int, "default": 5_000_000}),
            (["--max-publish-cells"], {"type": int, "default": 20_000}),
        ],
    )
    add("features")
    add("train", extra=[(["--model"], {"required": True})])
    add("evaluate")
    add("select-best")
    add("publish", extra=[(["--source-gold-version"], {"type": int, "default": None})])

    a = p.parse_args(argv)
    run_id = getattr(a, "run_id", None) or _run_id()
    out = _dispatch(a, run_id)
    if out is not None:
        print(json.dumps(out, default=str, indent=2))


def _dispatch(a, run_id: str):
    c = a.cmd
    ws = Path(a.workspace_dir) if getattr(a, "workspace_dir", None) else None
    if c == "db-init":
        from . import db

        db.db_init()
        return {"status": "ok"}
    if c == "ingest":
        from .ingest import ingest

        return ingest(a.year, a.force, source=a.source, job_id=a.job_id, workspace_dir=ws)
    if c == "silver":
        from .silver import silver

        return silver(a.year, run_id, a.force, workspace_dir=ws, job_id=a.job_id)
    if c == "profile":
        from .profile import profile

        return profile(a.year)
    if c == "cleanup-raw":
        from .ingest import cleanup_raw

        return cleanup_raw(a.year, workspace_dir=ws)
    if c == "stats":
        from .stats import compute_yearly_stats

        return compute_yearly_stats(run_id)
    if c in ("build-gold", "quality-gate", "swap-gold", "report"):
        from . import gold

        if c == "build-gold":
            return gold.build_gold(
                run_id,
                candidate_years=a.years or None,
                workspace_dir=ws,
                strict_mode=not a.non_strict,
            )
        if c == "quality-gate":
            return gold.quality_gate(
                run_id,
                requested_years=a.years or None,
                strict_mode=not a.non_strict,
            )
        if c == "swap-gold":
            return gold.swap_gold(run_id, workspace_dir=ws, candidate_years=a.years or None)
        return gold.quality_report(run_id, a.years, lenient=a.lenient, published=a.published)
    from . import train

    if c == "params":
        train.write_params(
            run_id,
            {
                "models": list(a.models),
                "train_end": a.train_end,
                "val_end": a.val_end,
                "test_end": a.test_end,
                "sample_rows": a.sample_rows,
                "max_publish_cells": a.max_publish_cells,
            },
        )
        return {"run_id": run_id, "status": "ok"}
    if c == "features":
        return train.build_features(run_id)
    if c == "train":
        return train.train_model(run_id, a.model)
    if c == "evaluate":
        return train.evaluate(run_id)
    if c == "select-best":
        return train.select_best(run_id)
    if c == "publish":
        return train.publish(run_id, source_gold_version=a.source_gold_version)
    raise SystemExit(f"perintah tidak dikenal: {c}")
