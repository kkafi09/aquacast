from datetime import date, datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel


class CellGroup(StrEnum):
    all = "all"
    low = "low"
    mid = "mid"
    high = "high"


class ImportanceMethod(StrEnum):
    gain = "gain"
    permutation = "permutation"
    coef = "coef"


class RunInfo(BaseModel):
    run_id: str
    created_at: datetime
    selected_model: str | None
    source_version: str | None
    split: dict[str, Any]
    config: dict[str, Any]


class ModelMetric(BaseModel):
    split: str
    scope: str
    scope_value: str
    n: int
    mae: float | None
    rmse: float | None
    r2: float | None
    mae_log: float | None
    rmse_log: float | None
    r2_log: float | None


class ModelInfo(BaseModel):
    model: str
    is_baseline: bool
    is_selected: bool
    metrics: list[ModelMetric]


class ModelsResponse(BaseModel):
    run: RunInfo | None
    models: list[ModelInfo]


class SeriesPoint(BaseModel):
    month: date
    split: str
    n_cells: int
    actual: float
    predicted: float
    provisional: bool


class ModelSeries(BaseModel):
    model: str
    is_baseline: bool
    is_selected: bool
    points: list[SeriesPoint]


class SeriesResponse(BaseModel):
    run_id: str | None
    cell_group: CellGroup
    provisional_from_year: int
    series: list[ModelSeries]


class PredictionCell(BaseModel):
    lat: float
    lon: float
    actual: float | None
    predicted: float
    error: float | None


class PredictionMapResponse(BaseModel):
    run_id: str | None
    model: str | None
    month: date | None
    split: str | None
    provisional: bool
    is_forecast: bool
    resolution_deg: float
    max_cells: int
    cell_count: int
    truncated: bool
    cells: list[PredictionCell]


class ImportanceItem(BaseModel):
    feature: str
    importance: float
    method: str


class ImportanceResponse(BaseModel):
    run_id: str | None
    model: str | None
    items: list[ImportanceItem]
