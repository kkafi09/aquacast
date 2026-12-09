import argparse
import json
from datetime import UTC, datetime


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
    add("ingest", year=True, force=True)
    add("silver", year=True, force=True)
    add("profile", year=True, run=False)
    add("cleanup-raw", year=True, run=False)
    add("build-gold")
    add("quality-gate")
    add("swap-gold")
    add("report", extra=[(["--years"], {"type": int, "nargs": "+", "required": True}), (["--lenient"], {"action": "store_true"})])
    add("params", extra=[
        (["--train-end"], {"type": int, "default": 2020}),
        (["--val-end"], {"type": int, "default": 2022}),
        (["--test-end"], {"type": int, "default": 2023}),
        (["--sample-rows"], {"type": int, "default": 5_000_000}),
        (["--max-publish-cells"], {"type": int, "default": 50_000}),
    ])
    add("features")
    add("train", extra=[(["--model"], {"required": True})])
    add("evaluate")
    add("select-best")
    add("publish")

    a = p.parse_args(argv)
    run_id = getattr(a, "run_id", None) or _run_id()
    out = _dispatch(a, run_id)
    if out is not None:
        print(json.dumps(out, default=str, indent=2))


def _dispatch(a, run_id: str):
    c = a.cmd
    if c == "db-init":
        from . import db

        db.db_init()
        return {"status": "ok"}
    if c == "ingest":
        from .ingest import ingest

        return ingest(a.year, a.force)
    if c == "silver":
        from .silver import silver

        return silver(a.year, run_id, a.force)
    if c == "profile":
        from .profile import profile

        return profile(a.year)
    if c == "cleanup-raw":
        from .ingest import cleanup_raw

        return cleanup_raw(a.year)
    if c in ("build-gold", "quality-gate", "swap-gold", "report"):
        from . import gold

        if c == "build-gold":
            return gold.build_gold(run_id)
        if c == "quality-gate":
            return gold.quality_gate(run_id)
        if c == "swap-gold":
            return gold.swap_gold(run_id)
        return gold.quality_report(run_id, a.years, a.lenient)
    from . import train

    if c == "params":
        train.write_params(run_id, {"train_end": a.train_end, "val_end": a.val_end, "test_end": a.test_end,
                                    "sample_rows": a.sample_rows, "max_publish_cells": a.max_publish_cells})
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
        return train.publish(run_id)
    raise SystemExit(f"perintah tidak dikenal: {c}")
