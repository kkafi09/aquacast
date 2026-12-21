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
    years_requested: list[int] | None = None
    years_reused: list[int] | None = None
    years_published: list[int] | None = None
    strict_mode: bool | None = None
    gate_ok: bool | None = None
    gate_error: str | None = None
    published: bool | None = None
    timings: dict[str, Any] | None = None


class QualityYear(BaseModel):
    year: int
    status: str
    rows_raw: int | None
    rows_silver: int | None
    rows_rejected: int | None
    checks: dict[str, Any]
    created_at: datetime


class YearlyStatItem(BaseModel):
    year: int
    run_id: str
    stats: dict[str, Any]
    updated_at: datetime


class PipelineReportResponse(BaseModel):
    data_version: DataVersionInfo | None
    gold_version: DataVersionInfo | None = None
    ml_version: DataVersionInfo | None = None
    available_years: list[int] = []
    run: RunSummary | None
    quality: list[QualityYear]
    yearly_stats: list[YearlyStatItem] = []


class PipelineStatusResponse(BaseModel):
    job_id: str | None = None
    year: int | None = None
    stage: str | None = None
    state: str = "idle"
    completed_steps: int | None = None
    total_steps: int | None = None
    started_at: datetime | None = None
    updated_at: datetime | None = None
    attempt: int = 0
    message: str | None = None
    gold_version: int | None = None
    gold_run_id: str | None = None
    gold_published_at: datetime | None = None
    ml_version: int | None = None
    ml_run_id: str | None = None
    ml_source_gold_version: int | None = None
    ml_state: str = "idle"
    ml_message: str | None = None
    active_years: list[int] = []
