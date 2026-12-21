from datetime import date

from sqlalchemy import Connection, Float, Integer, case, cast, func, select

from app.shared import tables as t
from app.shared.params import BBox


def current_run(conn: Connection):
    r = t.model_runs
    stmt = (
        select(
            r.c.run_id,
            r.c.created_at,
            r.c.selected_model,
            r.c.source_version,
            r.c.split,
            r.c.config,
        )
        .where(r.c.is_current)
        .order_by(r.c.created_at.desc())
        .limit(1)
    )
    return conn.execute(stmt).first()


def metrics(conn: Connection, run_id: str, split: str | None):
    m = t.model_metrics
    conds = [m.c.run_id == run_id]
    if split is not None:
        conds.append(m.c.split == split)
    stmt = (
        select(
            m.c.model,
            m.c.is_baseline,
            m.c.split,
            m.c.scope,
            m.c.scope_value,
            m.c.n,
            m.c.mae,
            m.c.rmse,
            m.c.r2,
            m.c.mae_log,
            m.c.rmse_log,
            m.c.r2_log,
        )
        .where(*conds)
        .order_by(m.c.is_baseline, m.c.model, m.c.split, m.c.scope, m.c.scope_value)
    )
    return conn.execute(stmt).all()


def model_flags(conn: Connection, run_id: str) -> dict[str, bool]:
    m = t.model_metrics
    stmt = (
        select(m.c.model, func.bool_or(m.c.is_baseline))
        .where(m.c.run_id == run_id)
        .group_by(m.c.model)
    )
    return {model: is_base for model, is_base in conn.execute(stmt)}


def series(
    conn: Connection,
    run_id: str,
    model: str | None,
    cell_group: str,
    month_from: date | None,
    month_to: date | None,
):
    s = t.predictions_series
    conds = [s.c.run_id == run_id, s.c.cell_group == cell_group]
    if model is not None:
        conds.append(s.c.model == model)
    if month_from is not None:
        conds.append(s.c.month >= month_from)
    if month_to is not None:
        conds.append(s.c.month <= month_to)
    stmt = (
        select(s.c.model, s.c.month, s.c.split, s.c.n_cells, s.c.actual, s.c.predicted)
        .where(*conds)
        .order_by(s.c.model, s.c.month)
    )
    return conn.execute(stmt).all()


def importance_methods(conn: Connection, run_id: str, model: str) -> list[str]:
    f = t.feature_importance
    stmt = (
        select(f.c.method)
        .where(f.c.run_id == run_id, f.c.model == model)
        .distinct()
    )
    return [r[0] for r in conn.execute(stmt).all()]


def importance(conn: Connection, run_id: str, model: str, method: str | None, limit: int):
    f = t.feature_importance
    conds = [f.c.run_id == run_id, f.c.model == model]
    if method is not None:
        conds.append(f.c.method == method)
    stmt = (
        select(f.c.feature, f.c.importance, f.c.method)
        .where(*conds)
        .order_by(f.c.importance.desc(), f.c.feature)
        .limit(limit)
    )
    return conn.execute(stmt).all()


def latest_forecast_month(conn: Connection, run_id: str) -> date | None:
    c = t.predictions_cell
    stmt = select(func.max(c.c.month)).where(c.c.run_id == run_id, c.c.split == "forecast")
    return conn.execute(stmt).scalar()


def month_split(conn: Connection, run_id: str, month: date, forecast_only: bool) -> str | None:
    c = t.predictions_cell
    conds = [c.c.run_id == run_id, c.c.month == month]
    if forecast_only:
        conds.append(c.c.split == "forecast")
    return conn.execute(select(func.min(c.c.split)).where(*conds)).scalar()


def _tenths(col):
    return cast(func.round(cast(col, Float) * 10), Integer)


def _block(col, step: int):
    return cast(func.floor(cast(_tenths(col), Float) / step) * step, Integer)


def _aggregated(run_id: str, month: date, split: str, bbox: BBox | None, step: int):
    c = t.predictions_cell
    conds = [c.c.run_id == run_id, c.c.month == month, c.c.split == split]
    if bbox is not None:
        conds += [
            c.c.cell_lat >= bbox.min_lat - 0.05,
            c.c.cell_lat <= bbox.max_lat,
            c.c.cell_lon >= bbox.min_lon - 0.05,
            c.c.cell_lon <= bbox.max_lon,
        ]
    lat = _block(c.c.cell_lat, step).label("lat")
    lon = _block(c.c.cell_lon, step).label("lon")
    return (
        select(
            lat,
            lon,
            func.sum(c.c.actual).label("actual"),
            func.sum(c.c.predicted).label("predicted"),
        )
        .where(*conds)
        .group_by(lat, lon)
    )


def count_cells(
    conn: Connection, run_id: str, month: date, split: str, bbox: BBox | None, step: int
) -> int:
    sub = _aggregated(run_id, month, split, bbox, step).subquery()
    return conn.execute(select(func.count()).select_from(sub)).scalar_one()


def cells(
    conn: Connection,
    run_id: str,
    month: date,
    split: str,
    bbox: BBox | None,
    step: int,
    limit: int,
):
    sub = _aggregated(run_id, month, split, bbox, step).subquery()
    err = case((sub.c.actual.is_(None), None), else_=sub.c.predicted - sub.c.actual)
    stmt = (
        select(sub.c.lat, sub.c.lon, sub.c.actual, sub.c.predicted, err)
        .order_by(sub.c.predicted.desc(), sub.c.lat, sub.c.lon)
        .limit(limit)
    )
    return conn.execute(stmt).all()
