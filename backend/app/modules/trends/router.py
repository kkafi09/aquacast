from typing import Annotated

from fastapi import APIRouter, Query

from app.modules.trends import service
from app.modules.trends.schemas import (
    AnomaliesResponse,
    MonthlyTrendResponse,
    SeasonalityResponse,
    YearlyTrendResponse,
)
from app.shared.params import EffortFiltersDep, YearRangeDep

router = APIRouter(prefix="/api/trends", tags=["trends"])


@router.get("/monthly", response_model=MonthlyTrendResponse, operation_id="getMonthlyTrend")
def get_monthly(filters: EffortFiltersDep) -> MonthlyTrendResponse:
    return service.get_monthly(filters)


@router.get("/yearly", response_model=YearlyTrendResponse, operation_id="getYearlyTrend")
def get_yearly(filters: EffortFiltersDep) -> YearlyTrendResponse:
    return service.get_yearly(filters)


@router.get("/seasonality", response_model=SeasonalityResponse, operation_id="getSeasonality")
def get_seasonality(years: YearRangeDep) -> SeasonalityResponse:
    return service.get_seasonality(years)


@router.get("/anomalies", response_model=AnomaliesResponse, operation_id="getAnomalies")
def get_anomalies(
    years: YearRangeDep,
    only_anomalies: bool = True,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
) -> AnomaliesResponse:
    return service.get_anomalies(years, only_anomalies, limit)
