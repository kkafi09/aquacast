from sqlalchemy import Connection, func, select

from app.modules.flags.schemas import FlagGroupBy
from app.shared import tables as t
from app.shared.filters import year_conditions
from app.shared.params import YearRange


def ranking(conn: Connection, f: YearRange, group_by: FlagGroupBy, limit: int):
    y = t.effort_flag_yearly
    key = y.c.flag if group_by == FlagGroupBy.flag else y.c.flag_group
    fh = func.sum(y.c.fishing_hours)
    group_col = func.min(y.c.flag_group) if group_by == FlagGroupBy.flag else None
    cols = [key, func.sum(y.c.hours), fh]
    if group_col is not None:
        cols.append(group_col)
    stmt = (
        select(*cols)
        .where(*year_conditions(y, f))
        .group_by(key)
        .order_by(fh.desc(), key)
        .limit(limit)
    )
    return conn.execute(stmt).all()


def total_fishing_hours(conn: Connection, f: YearRange) -> float:
    y = t.effort_flag_yearly
    stmt = select(func.coalesce(func.sum(y.c.fishing_hours), 0.0)).where(*year_conditions(y, f))
    return conn.execute(stmt).scalar_one()
