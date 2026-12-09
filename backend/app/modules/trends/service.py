from app.modules.trends import repository as repo
from app.modules.trends.schemas import (
    AnomaliesResponse,
    AnomalyPoint,
    MonthlyPoint,
    MonthlyTrendResponse,
    SeasonalityPoint,
    SeasonalityProfilePoint,
    SeasonalityResponse,
    YearlyPoint,
    YearlyTrendResponse,
)
from app.shared.cache import cache
from app.shared.db import read_conn
from app.shared.params import EffortFilters, YearRange
from app.shared.util import ratio


def get_monthly(f: EffortFilters) -> MonthlyTrendResponse:
    f.validate()

    def build() -> MonthlyTrendResponse:
        with read_conn() as conn:
            rows = repo.monthly(conn, f)
        return MonthlyTrendResponse(
            points=[
                MonthlyPoint(
                    date=d,
                    year=y,
                    month=mo,
                    hours=h,
                    fishing_hours=fh,
                    fishing_ratio=ratio(fh, h),
                )
                for d, y, mo, h, fh in rows
            ]
        )

    return cache.get_or_set(("trends.monthly", f), build)


def get_yearly(f: EffortFilters) -> YearlyTrendResponse:
    f.validate()

    def build() -> YearlyTrendResponse:
        with read_conn() as conn:
            rows = repo.yearly(conn, f)
        return YearlyTrendResponse(
            points=[
                YearlyPoint(year=y, hours=h, fishing_hours=fh, fishing_ratio=ratio(fh, h))
                for y, h, fh in rows
            ]
        )

    return cache.get_or_set(("trends.yearly", f), build)


def get_seasonality(f: YearRange) -> SeasonalityResponse:
    f.validate()

    def build() -> SeasonalityResponse:
        with read_conn() as conn:
            profile = repo.seasonality_profile(conn, f)
            series = repo.seasonality_series(conn, f)
        return SeasonalityResponse(
            profile=[
                SeasonalityProfilePoint(month=mo, avg_hours=h, avg_fishing_hours=fh, n_years=n)
                for mo, h, fh, n in profile
            ],
            series=[
                SeasonalityPoint(year=y, month=mo, hours=h, fishing_hours=fh)
                for y, mo, h, fh in series
            ],
        )

    return cache.get_or_set(("trends.seasonality", f), build)


def get_anomalies(f: YearRange, only_anomalies: bool, limit: int) -> AnomaliesResponse:
    f.validate()

    def build() -> AnomaliesResponse:
        with read_conn() as conn:
            rows = repo.anomalies(conn, f, only_anomalies, limit)
        return AnomaliesResponse(
            items=[
                AnomalyPoint(
                    date=d,
                    year=y,
                    month=mo,
                    fishing_hours=fh,
                    baseline=b,
                    zscore=z,
                    is_anomaly=a,
                )
                for d, y, mo, fh, b, z, a in rows
            ]
        )

    return cache.get_or_set(("trends.anomalies", f, only_anomalies, limit), build)
