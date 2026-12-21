import re
from datetime import datetime
from pathlib import Path

from airflow.sdk import DAG, Param, task, task_group

DEFAULT_YEARS = [2012, 2013, 2014, 2015, 2016]


def _rid(context) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]", "_", context["run_id"])


def _workspace(context) -> Path | None:
    from pipeline.shared.config import get_settings

    jid = str(context["params"].get("job_id") or "").strip()
    return (get_settings().workspaces_dir / jid) if jid else None


with DAG(
    dag_id="gfw_pipeline",
    schedule=None,
    start_date=datetime(2026, 1, 1),
    catchup=False,
    max_active_runs=1,
    tags=["gfw"],
    params={
        "years": Param(
            DEFAULT_YEARS,
            type="array",
            items={"type": "integer"},
            description="tahun yang diproses",
        ),
        "force": Param(False, type="boolean"),
        "keep_raw": Param(False, type="boolean"),
        "start_at": Param("ingest", type="string", enum=["ingest", "gold"]),
        "strict_mode": Param(True, type="boolean"),
        "source": Param("zenodo", type="string", enum=["zenodo", "upload"]),
        "job_id": Param("", type="string"),
    },
) as dag:

    @task(retries=2)
    def resolve_years(**context) -> list[int]:
        from pipeline import zenodo

        p = context["params"]
        years = sorted({int(y) for y in p["years"]})
        if not years or min(years) < 2012 or max(years) > 2024:
            raise ValueError("years harus di dalam 2012-2024")
        if p["source"] == "zenodo" and p["start_at"] == "ingest":
            zenodo.get_record()
        return years if p["start_at"] == "ingest" else []

    @task_group
    def per_year(year: int):
        @task(pool="zenodo_download", retries=3, retry_delay=30, retry_exponential_backoff=True)
        def ingest(year: int, **context):
            from pipeline.ingest import ingest as run

            p = context["params"]
            jid = str(p.get("job_id") or "").strip() or None
            return run(
                year,
                force=bool(p["force"]),
                source=str(p["source"]),
                job_id=jid,
                workspace_dir=_workspace(context),
            )

        @task(pool="heavy", retries=1)
        def silver(year: int, ingested, **context):
            from pipeline.silver import silver as run

            p = context["params"]
            jid = str(p.get("job_id") or "").strip() or None
            return run(
                year,
                _rid(context),
                force=bool(p["force"]),
                workspace_dir=_workspace(context),
                job_id=jid,
            )

        @task(pool="heavy", retries=1)
        def profile(year: int, built, **context):
            from pipeline.events import emit_event
            from pipeline.profile import profile as run

            p = context["params"]
            jid = str(p.get("job_id") or "").strip() or None
            emit_event(
                jid,
                "profil",
                "running",
                year=year,
                completed_steps=3,
                total_steps=7,
                message=f"Memeriksa kualitas data {year}",
            )
            # profil selalu dijalankan pada partisi kandidat setelah silver selesai
            ws = _workspace(context)
            if ws and (ws / "silver" / f"year={year}").exists():
                return {
                    "year": year,
                    "status": "deferred_to_swap",
                    "rows": built.get("rows_silver"),
                }
            return run(year)

        @task(retries=1)
        def cleanup_raw(year: int, profiled, **context):
            if context["params"]["keep_raw"]:
                return {"year": year, "status": "kept"}
            from pipeline.ingest import cleanup_raw as run

            return run(year, workspace_dir=_workspace(context))

        i = ingest(year)
        s = silver(year, i)
        p = profile(year, s)
        return cleanup_raw(year, p)

    @task(pool="heavy", retries=1, trigger_rule="all_done")
    def build_gold(**context):
        from pipeline.gold import build_gold as run
        from pipeline.shared.config import get_settings

        p = context["params"]
        ti = context["ti"]
        req_years = sorted({int(y) for y in p["years"]})
        strict = bool(p.get("strict_mode", True))
        jid = str(p.get("job_id") or "").strip() or None
        ws = _workspace(context)

        failed_years: list[int] = []
        if p["start_at"] == "ingest":
            raw_res = ti.xcom_pull(task_ids="per_year.silver")
            res_list = [r for r in (raw_res or []) if isinstance(r, dict)]
            ok_years = {int(r["year"]) for r in res_list if r.get("year") is not None}
            failed_years = [y for y in req_years if y not in ok_years]
            if not ok_years and not list((get_settings().silver_dir / "_quality").glob("*.json")):
                raise RuntimeError("tidak ada tahun silver yang berhasil")
            if strict and failed_years:
                raise RuntimeError(f"strict mode menolak build_gold; tahun gagal: {failed_years}")
        else:
            ok_years = set()
            if not list((get_settings().silver_dir / "_quality").glob("*.json")):
                raise RuntimeError("tidak ada tahun silver yang tersedia")

        return run(
            _rid(context),
            candidate_years=req_years if p["start_at"] == "ingest" else None,
            workspace_dir=ws,
            strict_mode=strict,
            failed_years=failed_years,
            job_id=jid,
        )

    @task(retries=0)
    def quality_gate(built, **context):
        from pipeline.gold import quality_gate as run

        p = context["params"]
        req_years = sorted({int(y) for y in p["years"]})
        strict = bool(p.get("strict_mode", True))
        jid = str(p.get("job_id") or "").strip() or None
        return run(
            _rid(context),
            requested_years=req_years if p["start_at"] == "ingest" else None,
            strict_mode=strict,
            job_id=jid,
        )

    @task(retries=1)
    def swap_gold(gated, **context):
        from pipeline.gold import swap_gold as run
        from pipeline.profile import profile as run_profile
        from pipeline.stats import compute_yearly_stats

        p = context["params"]
        req_years = sorted({int(y) for y in p["years"]})
        jid = str(p.get("job_id") or "").strip() or None
        ws = _workspace(context)
        res = run(
            _rid(context),
            workspace_dir=ws,
            candidate_years=req_years if ws else None,
            job_id=jid,
        )
        # perbarui profil dan statistik deskriptif setelah swap sukses
        for y in req_years:
            if p["start_at"] == "ingest" and ws:
                try:
                    run_profile(y)
                except Exception:
                    pass
        try:
            compute_yearly_stats(_rid(context))
        except Exception:
            pass
        return res

    @task(retries=0, trigger_rule="all_done")
    def quality_report(swapped, **context):
        from pipeline.gold import quality_report as run

        p = context["params"]
        ti = context["ti"]
        years = sorted({int(y) for y in p["years"]})
        strict = bool(p.get("strict_mode", True))
        raw_res = ti.xcom_pull(task_ids="per_year.silver") if p["start_at"] == "ingest" else []
        res_list = [r for r in (raw_res or []) if isinstance(r, dict)]
        reused = [int(r["year"]) for r in res_list if r.get("status") == "reused"]
        ok_silver = {int(r["year"]) for r in res_list if r.get("year") is not None}
        failed_override = (
            [y for y in years if y not in ok_silver] if p["start_at"] == "ingest" else []
        )

        gated = ti.xcom_pull(task_ids="quality_gate")
        gate_ok = bool(gated and gated.get("ok"))
        published = bool(isinstance(swapped, dict) and swapped.get("data_version"))
        gate_error = None if gate_ok else "quality_gate gagal atau belum selesai"

        report = run(
            _rid(context),
            years,
            lenient=p["start_at"] == "gold",
            years_reused=reused,
            years_failed_override=failed_override,
            strict_mode=strict,
            gate_ok=gate_ok,
            gate_error=gate_error,
            published=published,
        )
        # pastikan status DAG tetap FAILED saat gate/publikasi gagal meski laporan berhasil dicatat
        if strict and (not gate_ok or not published or failed_override):
            raise RuntimeError(
                f"pipeline tidak dipublikasikan: gate_ok={gate_ok}, published={published}, "
                f"years_failed={failed_override}"
            )
        return report

    years = resolve_years()
    cleaned = per_year.expand(year=years)
    built = build_gold()
    cleaned >> built
    swapped = swap_gold(quality_gate(built))
    quality_report(swapped)
