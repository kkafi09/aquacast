from app.modules.pipeline import repository as repo
from app.modules.pipeline.schemas import (
    DataVersionInfo,
    PipelineReportResponse,
    PipelineStatusResponse,
    QualityYear,
    RunSummary,
    YearlyStatItem,
)
from app.shared.cache import cache
from app.shared.db import read_conn


def _ver_info(row) -> DataVersionInfo | None:
    if not row:
        return None
    return DataVersionInfo(id=row[0], kind=row[1], run_id=row[2], created_at=row[3])


def _build_report() -> PipelineReportResponse:
    with read_conn() as conn:
        version = repo.latest_version(conn)
        gv = repo.latest_version_by_kind(conn, "gold")
        mv = repo.latest_version_by_kind(conn, "ml")
        avail_years = repo.active_years(conn)
        run = repo.latest_run(conn)
        quality = repo.quality(conn, run[0]) if run else []
        stats = repo.yearly_stats(conn)
    return PipelineReportResponse(
        data_version=_ver_info(version),
        gold_version=_ver_info(gv),
        ml_version=_ver_info(mv),
        available_years=avail_years,
        run=RunSummary(
            run_id=run[0],
            finished_at=run[1],
            years_ok=run[2],
            years_failed=run[3],
            source_version=run[4],
            reconciliation=run[5],
            years_requested=run[6],
            years_reused=run[7],
            years_published=run[8],
            strict_mode=run[9],
            gate_ok=run[10],
            gate_error=run[11],
            published=run[12],
            timings=run[13],
        )
        if run
        else None,
        quality=[
            QualityYear(
                year=y,
                status=s,
                rows_raw=rr,
                rows_silver=rs,
                rows_rejected=rj,
                checks=c,
                created_at=ca,
            )
            for y, s, rr, rs, rj, c, ca in quality
        ],
        yearly_stats=[
            YearlyStatItem(year=y, run_id=rid, stats=st, updated_at=ua)
            for y, rid, st, ua in stats
        ],
    )


def get_report() -> PipelineReportResponse:
    return cache.get_or_set(("pipeline.report",), _build_report)


def get_status() -> PipelineStatusResponse:
    # status tidak memakai cache agar pembaruan versi dan progres impor segera terlihat
    with read_conn() as conn:
        latest_id = repo.latest_version_id(conn)
        cache.sync_version(latest_id)
        gv = repo.latest_version_by_kind(conn, "gold")
        mv = repo.latest_version_by_kind(conn, "ml")
        avail_years = repo.active_years(conn)
        row = repo.status_row(conn)

    if not row:
        return PipelineStatusResponse(
            gold_version=int(gv[0]) if gv else None,
            gold_run_id=gv[2] if gv else None,
            gold_published_at=gv[3] if gv else None,
            ml_version=int(mv[0]) if mv else None,
            ml_run_id=mv[2] if mv else None,
            ml_source_gold_version=int(mv[4]) if (mv and mv[4] is not None) else None,
            ml_state="succeeded" if mv else "idle",
            active_years=avail_years,
        )

    return PipelineStatusResponse(
        job_id=row[0],
        year=row[1],
        stage=row[2],
        state=row[3] or "idle",
        completed_steps=row[4],
        total_steps=row[5],
        started_at=row[6],
        updated_at=row[7],
        attempt=row[8] or 0,
        message=row[9],
        gold_version=int(gv[0]) if gv else row[10],
        gold_run_id=gv[2] if gv else row[11],
        gold_published_at=gv[3] if gv else row[12],
        ml_version=int(mv[0]) if mv else row[13],
        ml_run_id=mv[2] if mv else row[14],
        ml_source_gold_version=int(mv[4]) if (mv and mv[4] is not None) else row[15],
        ml_state=row[16] or ("succeeded" if mv else "idle"),
        ml_message=row[17],
        active_years=avail_years or (row[18] or []),
    )
