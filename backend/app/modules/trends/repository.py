from sqlalchemy import Connection, func, select

from app.shared import tables as t
from app.shared.filters import effort_conditions, year_conditions
from app.shared.params import EffortFilters, YearRange


def monthly(conn: Connection, f: EffortFilters):
    m = t.effort_monthly
    stmt = (
        select(
            m.c.date,
            m.c.year,
            m.c.month,
            func.sum(m.c.hours),
            func.sum(m.c.fishing_hours),
        )
        .where(*effort_conditions(m, f))
        .group_by(m.c.date, m.c.year, m.c.month)
        .order_by(m.c.date)
    )
    return conn.execute(stmt).all()


def yearly(conn: Connection, f: EffortFilters):
    m = t.effort_monthly
    stmt = (
        select(m.c.year, func.sum(m.c.hours), func.sum(m.c.fishing_hours))
        .where(*effort_conditions(m, f))
        .group_by(m.c.year)
        .order_by(m.c.year)
    )
    return conn.execute(stmt).all()


def seasonality_profile(conn: Connection, f: YearRange):
    s = t.seasonality_monthly
    stmt = (
        select(
            s.c.month,
            func.avg(s.c.hours),
            func.avg(s.c.fishing_hours),
            func.count(),
        )
        .where(*year_conditions(s, f))
        .group_by(s.c.month)
        .order_by(s.c.month)
    )
    return conn.execute(stmt).all()


def seasonality_series(conn: Connection, f: YearRange):
    s = t.seasonality_monthly
    stmt = (
        select(s.c.year, s.c.month, s.c.hours, s.c.fishing_hours)
        .where(*year_conditions(s, f))
        .order_by(s.c.year, s.c.month)
    )
    return conn.execute(stmt).all()


def anomalies(conn: Connection, f: YearRange, only_anomalies: bool, limit: int):
    a = t.anomaly_monthly
    conds = year_conditions(a, f)
    if only_anomalies:
        conds.append(a.c.is_anomaly)
    stmt = (
        select(
            a.c.date,
            a.c.year,
            a.c.month,
            a.c.fishing_hours,
            a.c.baseline,
            a.c.zscore,
            a.c.is_anomaly,
        )
        .where(*conds)
        .order_by(func.abs(a.c.zscore).desc().nulls_last(), a.c.date)
        .limit(limit)
    )
    return conn.execute(stmt).all()
