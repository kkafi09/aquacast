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
        "models": Param(
            ["lr", "xgb"],
            type="array",
            items={"type": "string", "enum": ["lr", "xgb"]},
        ),
        "train_end": Param(2020, type="integer", description="tahun target terakhir untuk train"),
        "val_end": Param(2022, type="integer"),
        "test_end": Param(2023, type="integer"),
        "sample_rows": Param(5_000_000, type="integer"),
        "max_publish_cells": Param(20_000, type="integer"),
        "job_id": Param("", type="string"),
        "source_gold_version": Param(0, type="integer"),
    },
) as dag:

    @task
    def init_params(**context) -> list[str]:
        from pipeline.train import write_params

        p = context["params"]
        models = list(p["models"])
        write_params(
            _rid(context),
            {
                "models": models,
                "train_end": int(p["train_end"]),
                "val_end": int(p["val_end"]),
                "test_end": int(p["test_end"]),
                "sample_rows": int(p["sample_rows"]),
                "max_publish_cells": int(p["max_publish_cells"]),
                "job_id": str(p.get("job_id") or "").strip() or None,
                "source_gold_version": int(p.get("source_gold_version") or 0) or None,
            },
        )
        return models

    @task(pool="heavy", retries=1)
    def build_features(models, **context):
        from pipeline.train import build_features as run

        jid = str(context["params"].get("job_id") or "").strip() or None
        return run(_rid(context), job_id=jid)

    @task(pool="heavy", retries=1)
    def train(model: str, ready, **context):
        from pipeline.train import train_model

        jid = str(context["params"].get("job_id") or "").strip() or None
        return train_model(_rid(context), model, job_id=jid)

    @task(pool="heavy", trigger_rule="all_done")
    def evaluate(trained, **context):
        from pipeline.train import evaluate as run

        ti = context["ti"]
        jid = str(context["params"].get("job_id") or "").strip() or None
        res_list = [r for r in (ti.xcom_pull(task_ids="train") or []) if isinstance(r, dict)]
        if not res_list:
            raise RuntimeError("tidak ada model yang berhasil dilatih")
        return run(_rid(context), job_id=jid)

    @task
    def select_best(evaluated, **context):
        from pipeline.train import select_best as run

        return run(_rid(context))

    @task(pool="heavy", retries=1)
    def publish_predictions(selected, **context):
        from pipeline.train import publish

        p = context["params"]
        jid = str(p.get("job_id") or "").strip() or None
        sgv = int(p.get("source_gold_version") or 0) or None
        return publish(_rid(context), source_gold_version=sgv, job_id=jid)

    models = init_params()
    feats = build_features(models)
    trained = train.partial(ready=feats).expand(model=models)
    publish_predictions(select_best(evaluate(trained)))
