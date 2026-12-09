from datetime import date
from typing import Annotated

from fastapi import APIRouter, Query

from app.modules.predictions import service
from app.modules.predictions.schemas import (
    CellGroup,
    ImportanceMethod,
    ImportanceResponse,
    ModelsResponse,
    PredictionMapResponse,
    SeriesResponse,
)
from app.shared.params import BBoxDep

router = APIRouter(prefix="/api/predictions", tags=["predictions"])

Model = Annotated[str | None, Query(min_length=1, max_length=64)]
MaxCells = Annotated[int, Query(ge=100, le=20000)]


@router.get("/models", response_model=ModelsResponse, operation_id="getPredictionModels")
def get_models(
    split: Annotated[str | None, Query(pattern="^(val|test)$")] = None,
) -> ModelsResponse:
    return service.get_models(split)


@router.get("/series", response_model=SeriesResponse, operation_id="getPredictionSeries")
def get_series(
    model: Model = None,
    cell_group: CellGroup = CellGroup.all,
    month_from: date | None = None,
    month_to: date | None = None,
) -> SeriesResponse:
    return service.get_series(model, cell_group, month_from, month_to)


@router.get("/map", response_model=PredictionMapResponse, operation_id="getPredictionMap")
def get_map(
    month: date,
    bbox: BBoxDep,
    model: Model = None,
    max_cells: MaxCells = 5000,
) -> PredictionMapResponse:
    return service.get_map(month, model, bbox, max_cells)


@router.get(
    "/forecast",
    response_model=PredictionMapResponse,
    operation_id="getPredictionForecast",
)
def get_forecast(
    bbox: BBoxDep,
    month: date | None = None,
    max_cells: MaxCells = 5000,
) -> PredictionMapResponse:
    return service.get_forecast(month, bbox, max_cells)


@router.get(
    "/importance",
    response_model=ImportanceResponse,
    operation_id="getFeatureImportance",
)
def get_importance(
    model: Model = None,
    method: ImportanceMethod | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
) -> ImportanceResponse:
    return service.get_importance(model, method, limit)
