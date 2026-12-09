from app.modules.pipeline import repository as repo
from app.modules.pipeline.schemas import (
    DataVersionInfo,
    PipelineReportResponse,
    QualityYear,
    RunSummary,
)
from app.shared.cache import cache
from app.shared.db import read_conn


def _build() -> PipelineReportResponse:
    with read_conn() as conn:
        version = repo.latest_version(conn)
        run = repo.latest_run(conn)
        quality = repo.quality(conn, run[0]) if run else []
    return PipelineReportResponse(
        data_version=DataVersionInfo(
            id=version[0], kind=version[1], run_id=version[2], created_at=version[3]
        )
        if version
        else None,
        run=RunSummary(
            run_id=run[0],
            finished_at=run[1],
            years_ok=run[2],
            years_failed=run[3],
            source_version=run[4],
            reconciliation=run[5],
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
    )


def get_report() -> PipelineReportResponse:
    return cache.get_or_set(("pipeline.report",), _build)
