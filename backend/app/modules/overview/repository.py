from sqlalchemy import Connection, distinct, func, select

from app.shared import tables as t
from app.shared.filters import effort_conditions
from app.shared.params import EffortFilters


def totals(conn: Connection, f: EffortFilters):
    m = t.effort_monthly
    stmt = select(
        func.coalesce(func.sum(m.c.hours), 0.0),
        func.coalesce(func.sum(m.c.fishing_hours), 0.0),
        func.count(distinct(m.c.flag)).filter(m.c.fishing_hours > 0),
    ).where(*effort_conditions(m, f))
    return conn.execute(stmt).one()


def top_by(conn: Connection, f: EffortFilters, column_name: str):
    m = t.effort_monthly
    col = m.c[column_name]
    total = func.sum(m.c.fishing_hours)
    stmt = (
        select(col, total)
        .where(*effort_conditions(m, f))
        .group_by(col)
        .having(total > 0)
        .order_by(total.desc(), col)
        .limit(1)
    )
    return conn.execute(stmt).first()
