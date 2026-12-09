from datetime import datetime
from typing import Any

from pydantic import BaseModel


class DataVersionInfo(BaseModel):
    id: int
    kind: str
    run_id: str
    created_at: datetime


class RunSummary(BaseModel):
    run_id: str
    finished_at: datetime
    years_ok: list[int]
    years_failed: list[int]
    source_version: str | None
    reconciliation: dict[str, Any]


class QualityYear(BaseModel):
    year: int
    status: str
    rows_raw: int | None
    rows_silver: int | None
    rows_rejected: int | None
    checks: dict[str, Any]
    created_at: datetime


class PipelineReportResponse(BaseModel):
    data_version: DataVersionInfo | None
    run: RunSummary | None
    quality: list[QualityYear]
