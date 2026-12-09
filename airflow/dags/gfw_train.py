import re
from datetime import datetime

from airflow.sdk import DAG, Param, task


def _rid(context) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]", "_", context["run_id"])


with DAG(
    dag_id="gfw_train",
    schedule=None,
    start_date=datetime(2026, 1, 1),
    catchup=False,
    max_active_runs=1,
    tags=["gfw", "ml"],
    params={
        "models": Param(["lr", "xgb"], type="array", items={"type": "string", "enum": ["lr", "xgb"]}),
        "train_end": Param(2020, type="integer", description="tahun target terakhir untuk train"),
        "val_end": Param(2022, type="integer"),
        "test_end": Param(2023, type="integer"),
        "sample_rows": Param(5_000_000, type="integer"),
        "max_publish_cells": Param(50_000, type="integer"),
    },
) as dag:

    @task
    def init_params(**context) -> list[str]:
        from pipeline.train import write_params

        p = context["params"]
        write_params(
            _rid(context),
            {k: p[k] for k in ("train_end", "val_end", "test_end", "sample_rows", "max_publish_cells")},
        )
        return list(p["models"])

    @task(pool="heavy", retries=1)
    def build_features(models, **context):
        from pipeline.train import build_features as run

        return run(_rid(context))

    @task(pool="heavy", retries=1)
    def train(model: str, ready, **context):
        from pipeline.train import train_model

        return train_model(_rid(context), model)

    @task(pool="heavy", trigger_rule="all_done")
    def evaluate(trained, **context):
        from pipeline.train import evaluate as run

        return run(_rid(context))

    @task
    def select_best(evaluated, **context):
        from pipeline.train import select_best as run

        return run(_rid(context))

    @task(pool="heavy", retries=1)
    def publish_predictions(selected, **context):
        from pipeline.train import publish

        return publish(_rid(context))

    models = init_params()
    feats = build_features(models)
    trained = train.partial(ready=feats).expand(model=models)
    publish_predictions(select_best(evaluate(trained)))
