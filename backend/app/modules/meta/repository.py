from sqlalchemy import Connection, func, select

from app.shared import tables as t


def year_bounds(conn: Connection):
    m = t.effort_monthly
    return conn.execute(select(func.min(m.c.year), func.max(m.c.year))).one()


def flags(conn: Connection):
    m = t.effort_monthly
    stmt = select(m.c.flag, func.min(m.c.flag_group)).group_by(m.c.flag).order_by(m.c.flag)
    return conn.execute(stmt).all()


def geartypes(conn: Connection):
    m = t.effort_monthly
    stmt = (
        select(m.c.geartype, func.min(m.c.geartype_parent))
        .group_by(m.c.geartype)
        .order_by(m.c.geartype)
    )
    return conn.execute(stmt).all()


def current_run(conn: Connection):
    r = t.model_runs
    stmt = (
        select(r.c.run_id, r.c.selected_model)
        .where(r.c.is_current)
        .order_by(r.c.created_at.desc())
        .limit(1)
    )
    return conn.execute(stmt).first()


def prediction_months(conn: Connection, run_id: str):
    c = t.predictions_cell
    s = t.predictions_series
    series = conn.execute(
        select(func.min(s.c.month), func.max(s.c.month)).where(s.c.run_id == run_id)
    ).one()
    forecast = conn.execute(
        select(func.max(c.c.month)).where(c.c.run_id == run_id, c.c.split == "forecast")
    ).scalar()
    cell = conn.execute(
        select(func.min(c.c.month), func.max(c.c.month)).where(
            c.c.run_id == run_id, c.c.split != "forecast"
        )
    ).one()
    firsts = [m for m in (series[0], cell[0]) if m]
    lasts = [m for m in (series[1], cell[1]) if m]
    return (min(firsts) if firsts else None, max(lasts) if lasts else None, forecast)
