import re
from datetime import datetime

from airflow.sdk import DAG, Param, task, task_group
from airflow.sdk.bases.operator import chain  # noqa: F401

DEFAULT_YEARS = [2012, 2013, 2014, 2015, 2016]


def _rid(context) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]", "_", context["run_id"])


with DAG(
    dag_id="gfw_pipeline",
    schedule=None,
    start_date=datetime(2026, 1, 1),
    catchup=False,
    max_active_runs=1,
    tags=["gfw"],
    params={
        "years": Param(DEFAULT_YEARS, type="array", items={"type": "integer"}, description="tahun yang diproses"),
        "force": Param(False, type="boolean"),
        "keep_raw": Param(False, type="boolean"),
        "start_at": Param("ingest", type="string", enum=["ingest", "gold"]),
    },
) as dag:

    @task(retries=2)
    def resolve_years(**context) -> list[int]:
        from pipeline import zenodo

        p = context["params"]
        years = sorted({int(y) for y in p["years"]})
        if not years or min(years) < 2012 or max(years) > 2024:
            raise ValueError("years harus di dalam 2012-2024")
        zenodo.get_record()
        return years if p["start_at"] == "ingest" else []

    @task_group
    def per_year(year: int):
        @task(pool="zenodo_download", retries=3, retry_delay=30, retry_exponential_backoff=True)
        def ingest(year: int, **context):
            from pipeline.ingest import ingest as run

            return run(year, force=bool(context["params"]["force"]))

        @task(pool="heavy", retries=1)
        def silver(year: int, ingested, **context):
            from pipeline.silver import silver as run

            return run(year, _rid(context), force=bool(context["params"]["force"]))

        @task(pool="heavy", retries=1)
        def profile(year: int, built):
            from pipeline.profile import profile as run

            return run(year)

        @task(retries=1)
        def cleanup_raw(year: int, profiled, **context):
            if context["params"]["keep_raw"]:
                return {"year": year, "status": "kept"}
            from pipeline.ingest import cleanup_raw as run

            return run(year)

        i = ingest(year)
        s = silver(year, i)
        p = profile(year, s)
        return cleanup_raw(year, p)

    @task(pool="heavy", retries=1, trigger_rule="all_done")
    def build_gold(**context):
        from pipeline.gold import build_gold as run
        from pipeline.shared.config import get_settings

        q = get_settings().silver_dir / "_quality"
        if not list(q.glob("*.json")):
            raise RuntimeError("tidak ada tahun silver yang berhasil")
        return run(_rid(context))

    @task(retries=0)
    def quality_gate(built, **context):
        from pipeline.gold import quality_gate as run

        return run(_rid(context))

    @task(retries=1)
    def swap_gold(gated, **context):
        from pipeline.gold import swap_gold as run

        return run(_rid(context))

    @task(retries=1, trigger_rule="all_done")
    def quality_report(swapped, **context):
        from pipeline.gold import quality_report as run

        p = context["params"]
        years = sorted({int(y) for y in p["years"]})
        return run(_rid(context), years, lenient=p["start_at"] == "gold")

    years = resolve_years()
    cleaned = per_year.expand(year=years)
    built = build_gold()
    cleaned >> built
    swapped = swap_gold(quality_gate(built))
    quality_report(swapped)
