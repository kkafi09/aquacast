import json
import shutil
from datetime import UTC, datetime
from functools import reduce
from pathlib import Path

from pyspark.sql import DataFrame, SparkSession, Window
from pyspark.sql import functions as F

from . import db
from . import manifest as mf
from .events import emit_event
from .shared.config import get_settings
from .shared.profiling import read_timings, track_stage
from .shared.schema import GEARTYPE_PARENT
from .shared.spark import get_spark

STAGING = "gold_next"
LIVE = "gold"
ANOMALY_Z = 2.0


def _read_partition_entries(spark: SparkSession, partitions: list[dict]) -> DataFrame:
    if not partitions:
        raise RuntimeError("daftar partisi silver kosong; tidak bisa membangun gold")
    frames = []
    for entry in partitions:
        p = Path(entry["path"])
        if not p.exists():
            raise FileNotFoundError(f"partisi manifest tidak ditemukan: {p}")
        base = p.parent
        frames.append(spark.read.option("basePath", str(base)).parquet(str(p)))
    df = reduce(lambda a, b: a.unionByName(b), frames)
    mapping = F.create_map(*[F.lit(x) for kv in GEARTYPE_PARENT.items() for x in kv])
    return df.withColumn(
        "geartype_parent", F.coalesce(mapping[F.col("geartype")], F.col("geartype"))
    ).withColumn(
        "flag_group", F.when(F.col("flag").startswith("UNKNOWN"), "unknown").otherwise("known")
    )


def read_silver(spark: SparkSession, partitions: list[dict] | None = None) -> DataFrame:
    entries = partitions if partitions is not None else mf.resolve_candidate_partitions()
    return _read_partition_entries(spark, entries)


def _sums():
    return [
        F.sum("hours").alias("hours"),
        F.sum("fishing_hours").alias("fishing_hours"),
        F.max("mmsi_present").alias("mmsi_present_max"),
    ]


def _write_pg(df: DataFrame, table: str, parts: int = 2) -> None:
    (
        df.coalesce(parts)
        .write.mode("append")
        .jdbc(db.jdbc_url(), f"{STAGING}.{table}", properties=db.jdbc_props())
    )


def _gold_tables(silver: DataFrame) -> dict[str, DataFrame]:
    monthly = silver.groupBy(
        "date", "year", "month", "flag", "flag_group", "geartype", "geartype_parent"
    ).agg(*_sums())
    monthly = monthly.withColumn(
        "fishing_ratio", F.when(F.col("hours") > 0, F.col("fishing_hours") / F.col("hours"))
    )
    grid = (
        silver.withColumn("cell_lat", F.floor("cell_ll_lat").cast("short"))
        .withColumn("cell_lon", F.floor("cell_ll_lon").cast("short"))
        .groupBy("year", "cell_lat", "cell_lon", "geartype", "geartype_parent")
        .agg(*_sums())
    )
    flag_yearly = silver.groupBy("year", "flag", "flag_group").agg(
        *_sums(), F.countDistinct("geartype").cast("short").alias("n_geartypes")
    )
    seasonality = silver.groupBy("year", "month").agg(
        F.sum("hours").alias("hours"), F.sum("fishing_hours").alias("fishing_hours")
    )
    by_month = silver.groupBy("date", "year", "month").agg(
        F.sum("fishing_hours").alias("fishing_hours")
    )
    w = Window.partitionBy("month")
    anomaly = (
        by_month.withColumn("baseline", F.avg("fishing_hours").over(w))
        .withColumn("_sd", F.stddev_pop("fishing_hours").over(w))
        .withColumn("_n", F.count("*").over(w))
        .withColumn(
            "zscore",
            F.when(
                (F.col("_n") >= 3) & (F.col("_sd") > 0),
                (F.col("fishing_hours") - F.col("baseline")) / F.col("_sd"),
            ),
        )
        .withColumn("is_anomaly", F.coalesce(F.abs(F.col("zscore")) > ANOMALY_Z, F.lit(False)))
        .drop("_sd", "_n")
    )
    return {
        "effort_monthly": monthly.select(
            "date", "year", "month", "flag", "flag_group", "geartype", "geartype_parent",
            "hours", "fishing_hours", "mmsi_present_max", "fishing_ratio",
        ),
        "effort_grid": grid.select(
            "year", "cell_lat", "cell_lon", "geartype", "geartype_parent",
            "hours", "fishing_hours", "mmsi_present_max",
        ),
        "effort_flag_yearly": flag_yearly.select(
            "year",
            "flag",
            "flag_group",
            "hours",
            "fishing_hours",
            "mmsi_present_max",
            "n_geartypes",
        ),
        "seasonality_monthly": seasonality.select("year", "month", "hours", "fishing_hours"),
        "anomaly_monthly": anomaly.select(
            "date", "year", "month", "fishing_hours", "baseline", "zscore", "is_anomaly"
        ),
    }


def effort_cell_month(silver: DataFrame) -> DataFrame:
    keys = ["date", "year", "month", "cell_ll_lat", "cell_ll_lon"]
    base = silver.groupBy(*keys).agg(
        F.sum("fishing_hours").alias("fishing_hours"),
        F.sum("hours").alias("hours"),
        F.countDistinct("flag").alias("n_flags"),
        F.max("mmsi_present").alias("mmsi_present_max"),
    )
    parent = silver.groupBy(*keys, "geartype_parent").agg(F.sum("hours").alias("parent_hours"))
    top = parent.groupBy(*keys).agg(F.max("parent_hours").alias("top_parent_hours"))
    out = base.join(top, keys).withColumn(
        "top_parent_share",
        F.when(F.col("hours") > 0, F.col("top_parent_hours") / F.col("hours")).otherwise(0.0),
    )
    return out.drop("top_parent_hours")


def _cell_month_staging_dir() -> Path:
    return get_settings().gold_dir / "_effort_cell_month_next"


def validate_gate_results(
    partitions: list[dict],
    silver_fh: float | None,
    silver_h: float | None,
    pg_totals: dict[str, tuple[float | None, float | None]],
    years_pg: list[int],
    *,
    requested_years: list[int] | None = None,
    failed_years: list[int] | None = None,
    strict_mode: bool = True,
) -> tuple[list[dict], list[str]]:
    """validasi rekonsiliasi silver vs gold_next dan kelengkapan tahun/bulan."""
    checks: list[dict] = []
    failed: list[str] = []

    def close(a, b):
        return abs((a or 0.0) - (b or 0.0)) <= 1e-6 * max(abs(b or 0.0), 1.0)

    sfh = float(silver_fh or 0.0)
    sh = float(silver_h or 0.0)
    for name, (fh, h) in pg_totals.items():
        gfh = float(fh or 0.0)
        fh_ok = close(gfh, sfh)
        h_ok = True if h is None else close(float(h), sh)
        ok = fh_ok and h_ok
        checks.append(
            {
                "table": name,
                "silver_fishing_hours": sfh,
                "gold_fishing_hours": gfh,
                "diff_fishing_hours": gfh - sfh,
                "silver_hours": sh,
                "gold_hours": float(h) if h is not None else None,
                "ok": ok,
            }
        )
        if not ok:
            failed.append(name)

    years_silver = sorted(int(p["year"]) for p in partitions)
    years_pg_sorted = sorted(int(y) for y in years_pg)
    years_ok = years_silver == years_pg_sorted
    checks.append(
        {
            "table": "years",
            "silver": years_silver,
            "gold": years_pg_sorted,
            "ok": years_ok,
        }
    )
    if not years_ok:
        failed.append("years")

    incomplete = {
        int(p["year"]): p.get("missing_months", [])
        for p in partitions
        if len(p.get("months", [])) != 12 or p.get("missing_months")
    }
    months_ok = not incomplete
    checks.append(
        {
            "table": "months_complete",
            "silver": {int(p["year"]): len(p.get("months", [])) for p in partitions},
            "gold": {"expected": 12, "incomplete": incomplete},
            "ok": months_ok,
        }
    )
    if strict_mode and not months_ok:
        failed.append("months_complete")

    if strict_mode and requested_years:
        req = sorted({int(y) for y in requested_years})
        missing_req = [y for y in req if y not in years_silver]
        req_fail = sorted({int(y) for y in (failed_years or [])})
        req_ok = not missing_req and not req_fail
        checks.append(
            {
                "table": "requested_years",
                "silver": missing_req,
                "gold": req_fail,
                "ok": req_ok,
            }
        )
        if not req_ok:
            failed.append("requested_years")

    return checks, failed


def build_gold(
    run_id: str,
    *,
    candidate_years: list[int] | None = None,
    workspace_dir: Path | None = None,
    strict_mode: bool = True,
    failed_years: list[int] | None = None,
    job_id: str | None = None,
) -> dict:
    cand_silver = (workspace_dir / "silver") if workspace_dir else None
    if strict_mode and failed_years:
        raise RuntimeError(f"strict mode menolak build_gold karena tahun gagal: {failed_years}")

    partitions = mf.resolve_candidate_partitions(candidate_years, cand_silver)
    manifest = mf.make_manifest(run_id, partitions)
    mf.write_run_manifest(run_id, manifest)

    emit_event(
        job_id,
        "agregasi",
        "running",
        year=candidate_years[0] if candidate_years and len(candidate_years) == 1 else None,
        completed_steps=4,
        total_steps=7,
        message=f"Menggabungkan {len(partitions)} tahun data menjadi kandidat gold",
    )
    with track_stage(run_id, "build_gold") as timing:
        spark = get_spark("gold")
        silver = read_silver(spark, partitions)

        db.create_schema("gold", STAGING, drop_existing=True)
        sizes: dict[str, int | None] = {}
        for table, df in _gold_tables(silver).items():
            _write_pg(df, table)
            sizes[table] = None
        db.add_indexes("gold", STAGING)
        for table in sizes:
            sizes[table] = db.fetch_all(f"select count(*) from {STAGING}.{table}")[0][0]

        out = _cell_month_staging_dir()
        if out.exists():
            shutil.rmtree(out)
        effort_cell_month(silver).repartition("year").write.mode("overwrite").partitionBy(
            "year", "month"
        ).parquet(str(out))
        timing["years"] = manifest["years"]
        timing["tables"] = sizes

    return {"run_id": run_id, "status": "built", "tables": sizes, "years": manifest["years"]}


def quality_gate(
    run_id: str,
    *,
    requested_years: list[int] | None = None,
    failed_years: list[int] | None = None,
    strict_mode: bool = True,
    job_id: str | None = None,
) -> dict:
    """rekonsiliasi silver manifest dengan gold_next (PostgreSQL); gagal bila tidak cocok."""
    emit_event(
        job_id,
        "verifikasi",
        "running",
        completed_steps=5,
        total_steps=7,
        message="Mencocokkan total jam, tahun, dan kelengkapan bulan",
    )
    manifest = mf.read_run_manifest(run_id)
    partitions = manifest["partitions"] if manifest else mf.resolve_candidate_partitions()
    with track_stage(run_id, "quality_gate"):
        spark = get_spark("gate")
        silver = read_silver(spark, partitions)
        tot = silver.agg(F.sum("fishing_hours").alias("fh"), F.sum("hours").alias("h")).first()
        pg = {
            "monthly": db.fetch_all(
                f"select sum(fishing_hours), sum(hours) from {STAGING}.effort_monthly"
            )[0],
            "grid": db.fetch_all(
                f"select sum(fishing_hours), sum(hours) from {STAGING}.effort_grid"
            )[0],
            "flag_yearly": db.fetch_all(
                f"select sum(fishing_hours), sum(hours) from {STAGING}.effort_flag_yearly"
            )[0],
            "seasonality": db.fetch_all(
                f"select sum(fishing_hours), sum(hours) from {STAGING}.seasonality_monthly"
            )[0],
            "anomaly": db.fetch_all(
                f"select sum(fishing_hours), null::double precision from {STAGING}.anomaly_monthly"
            )[0],
        }
        years_pg = sorted(
            r[0] for r in db.fetch_all(f"select distinct year from {STAGING}.effort_monthly")
        )
        checks, failed = validate_gate_results(
            partitions,
            tot["fh"],
            tot["h"],
            pg,
            years_pg,
            requested_years=requested_years,
            failed_years=failed_years,
            strict_mode=strict_mode,
        )
        result = {
            "run_id": run_id,
            "strict_mode": strict_mode,
            "checks": checks,
            "years": sorted(int(p["year"]) for p in partitions),
            "failed": failed,
            "ok": not failed,
        }
        path = get_settings().data_dir / "_runs" / run_id
        path.mkdir(parents=True, exist_ok=True)
        (path / "reconciliation.json").write_text(json.dumps(result, indent=2, default=str))
        if failed:
            msg = f"quality gate gagal: {failed}"
            emit_event(
                job_id,
                "verifikasi",
                "failed",
                completed_steps=5,
                total_steps=7,
                message=msg,
            )
            raise RuntimeError(msg)
    return result


def _promote_workspace_silver(workspace_dir: Path, years: list[int]) -> None:
    s = get_settings()
    ws_silver = workspace_dir / "silver"
    if not ws_silver.exists():
        return
    for y in years:
        src = ws_silver / f"year={y}"
        if src.exists():
            dst = s.silver_dir / f"year={y}"
            tmp_old = s.silver_dir / f".old_year={y}"
            if tmp_old.exists():
                shutil.rmtree(tmp_old)
            if dst.exists():
                dst.rename(tmp_old)
            src.rename(dst)
            if tmp_old.exists():
                shutil.rmtree(tmp_old)
        qsrc = ws_silver / "_quality" / f"{y}.json"
        if qsrc.exists():
            qdst = s.silver_dir / "_quality" / f"{y}.json"
            qdst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(qsrc, qdst)
        rsrc = ws_silver / "_rejected" / f"year={y}"
        if rsrc.exists():
            rdst = s.silver_dir / "_rejected" / f"year={y}"
            if rdst.exists():
                shutil.rmtree(rdst)
            rdst.parent.mkdir(parents=True, exist_ok=True)
            rsrc.rename(rdst)
        imeta = workspace_dir / f"ingest_{y}.json"
        if imeta.exists():
            mp = s.raw_dir / "manifest.json"
            m = json.loads(mp.read_text()) if mp.exists() else {"years": {}}
            meta = json.loads(imeta.read_text())
            ver = meta.pop("source_version", None)
            if ver:
                m["record"] = {"id": s.zenodo_record_id, "version": ver}
            m["years"][str(y)] = meta
            mp.parent.mkdir(parents=True, exist_ok=True)
            tmp = mp.with_suffix(".tmp")
            tmp.write_text(json.dumps(m, indent=2, sort_keys=True))
            tmp.replace(mp)


def _promote_cell_month() -> None:
    s = get_settings()
    staged = _cell_month_staging_dir()
    if not staged.exists():
        return
    live = s.gold_dir / "effort_cell_month"
    old = s.gold_dir / "_effort_cell_month_old"
    if old.exists():
        shutil.rmtree(old)
    if live.exists():
        live.rename(old)
    staged.rename(live)
    if old.exists():
        shutil.rmtree(old)


def swap_gold(
    run_id: str,
    *,
    workspace_dir: Path | None = None,
    candidate_years: list[int] | None = None,
    job_id: str | None = None,
) -> dict:
    s = get_settings()
    run_mf = mf.read_run_manifest(run_id)
    with db.publish_lock(), track_stage(run_id, "swap_gold"):
        if workspace_dir and candidate_years:
            _promote_workspace_silver(workspace_dir, candidate_years)
        _promote_cell_month()
        years = run_mf["years"] if run_mf else []
        # perbarui path manifest agar selalu menunjuk silver aktif setelah promosi
        promoted_parts = [mf.build_partition_entry(int(y), s.silver_dir) for y in years]
        src_ver = None
        mp = s.raw_dir / "manifest.json"
        if mp.exists():
            src_ver = json.loads(mp.read_text()).get("record", {}).get("version")
        final_manifest = mf.make_manifest(run_id, promoted_parts, source_version=src_ver)
        version = db.swap_schema(
            "gold",
            STAGING,
            LIVE,
            run_id,
            manifest=final_manifest,
            active_years=years,
            job_id=job_id,
        )
        mf.write_active_manifest(final_manifest)
        mf.write_run_manifest(run_id, final_manifest)
    if workspace_dir and workspace_dir.exists():
        shutil.rmtree(workspace_dir, ignore_errors=True)
    year_lbl = f"{min(years)}–{max(years)}" if years else "-"
    emit_event(
        job_id,
        "publikasi",
        "succeeded",
        completed_steps=7,
        total_steps=7,
        message=f"Data {year_lbl} tersedia",
        detail={"gold_version": version, "years": years},
    )
    return {"run_id": run_id, "data_version": version, "years": years}


def quality_report(
    run_id: str,
    years: list[int],
    lenient: bool = False,
    *,
    years_reused: list[int] | None = None,
    years_failed_override: list[int] | None = None,
    strict_mode: bool = True,
    gate_ok: bool | None = None,
    gate_error: str | None = None,
    published: bool = False,
) -> dict:
    s = get_settings()
    ok: list[int] = []
    reused: list[int] = sorted({int(y) for y in (years_reused or [])})
    failed: list[int] = []
    forced_fail = set(years_failed_override or [])

    for y in years:
        qp = s.silver_dir / "_quality" / f"{y}.json"
        q = json.loads(qp.read_text()) if qp.exists() else None
        is_reused = y in reused or (
            q is not None and q.get("last_seen_run") == run_id and q.get("run_id") != run_id
        )
        good = (
            y not in forced_fail
            and q is not None
            and (lenient or run_id in (q.get("run_id"), q.get("last_seen_run")))
        )
        if good:
            ok.append(y)
            if is_reused and y not in reused:
                reused.append(y)
            status = "reused" if is_reused else "ok"
        else:
            failed.append(y)
            status = "failed"
        checks = q["rejected_by_reason"] if q else {}
        db.execute(
            "insert into ops.quality_report "
            "(run_id, year, status, rows_raw, rows_silver, rows_rejected, checks) "
            "values (%s,%s,%s,%s,%s,%s,%s::jsonb) on conflict (run_id, year) do update set "
            "status = excluded.status, rows_raw = excluded.rows_raw, "
            "rows_silver = excluded.rows_silver, rows_rejected = excluded.rows_rejected, "
            "checks = excluded.checks, created_at = now()",
            (
                run_id, y, status,
                q and q["rows_raw"], q and q["rows_silver"], q and q["rows_rejected"],
                json.dumps(checks),
            ),
        )

    rec = s.data_dir / "_runs" / run_id / "reconciliation.json"
    recon = json.loads(rec.read_text()) if rec.exists() else {}
    if gate_ok is None and recon:
        gate_ok = bool(recon.get("ok"))
    run_mf = mf.read_run_manifest(run_id) or {}
    years_pub = run_mf.get("years", []) if published else []
    mp = s.raw_dir / "manifest.json"
    manifest_raw = json.loads(mp.read_text()) if mp.exists() else {}
    version = manifest_raw.get("record", {}).get("version")
    timings = read_timings(run_id)

    db.execute(
        "insert into ops.run_summary "
        "(run_id, years_ok, years_failed, source_version, reconciliation, "
        "years_requested, years_reused, years_published, strict_mode, gate_ok, gate_error, "
        "published, manifest, timings) "
        "values (%s,%s,%s,%s,%s::jsonb,%s,%s,%s,%s,%s,%s,%s,%s::jsonb,%s::jsonb) "
        "on conflict (run_id) do update set "
        "years_ok = excluded.years_ok, years_failed = excluded.years_failed, "
        "source_version = excluded.source_version, reconciliation = excluded.reconciliation, "
        "years_requested = excluded.years_requested, years_reused = excluded.years_reused, "
        "years_published = excluded.years_published, strict_mode = excluded.strict_mode, "
        "gate_ok = excluded.gate_ok, gate_error = excluded.gate_error, "
        "published = excluded.published, manifest = excluded.manifest, "
        "timings = excluded.timings, finished_at = now()",
        (
            run_id, ok, failed, version, json.dumps(recon, default=str),
            years, sorted(reused), years_pub, strict_mode, gate_ok, gate_error,
            published, json.dumps(run_mf, default=str) if run_mf else None,
            json.dumps(timings, default=str),
        ),
    )

    md = [
        f"# Laporan kualitas {run_id}",
        f"Dibuat: {datetime.now(UTC).isoformat(timespec='seconds')}",
        "",
        f"- Tahun diminta: {years}",
        f"- Tahun sukses: {ok}",
        f"- Tahun dipakai ulang: {sorted(reused)}",
        f"- Tahun gagal: {failed}",
        f"- Tahun diterbitkan: {years_pub}",
        f"- Mode ketat: {strict_mode}",
        f"- Quality gate: {gate_ok}",
        f"- Dipublikasikan: {published}",
        f"- Versi sumber: {version}",
        "",
    ]
    out = s.data_dir / "_runs" / run_id
    out.mkdir(parents=True, exist_ok=True)
    (out / "quality.md").write_text("\n".join(md))
    return {
        "run_id": run_id,
        "years_requested": years,
        "years_ok": ok,
        "years_reused": sorted(reused),
        "years_failed": failed,
        "years_published": years_pub,
        "gate_ok": gate_ok,
        "published": published,
    }
