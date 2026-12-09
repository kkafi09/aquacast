from datetime import date

from pydantic import BaseModel


class MonthlyPoint(BaseModel):
    date: date
    year: int
    month: int
    hours: float
    fishing_hours: float
    fishing_ratio: float | None


class MonthlyTrendResponse(BaseModel):
    points: list[MonthlyPoint]


class YearlyPoint(BaseModel):
    year: int
    hours: float
    fishing_hours: float
    fishing_ratio: float | None


class YearlyTrendResponse(BaseModel):
    points: list[YearlyPoint]


class SeasonalityProfilePoint(BaseModel):
    month: int
    avg_hours: float
    avg_fishing_hours: float
    n_years: int


class SeasonalityPoint(BaseModel):
    year: int
    month: int
    hours: float
    fishing_hours: float


class SeasonalityResponse(BaseModel):
    profile: list[SeasonalityProfilePoint]
    series: list[SeasonalityPoint]


class AnomalyPoint(BaseModel):
    date: date
    year: int
    month: int
    fishing_hours: float
    baseline: float
    zscore: float | None
    is_anomaly: bool


class AnomaliesResponse(BaseModel):
    items: list[AnomalyPoint]
