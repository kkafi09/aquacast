from sqlalchemy import Connection, func, select

from app.modules.gears.schemas import GearLevel
from app.shared import tables as t
from app.shared.filters import effort_conditions
from app.shared.params import EffortFilters


def distribution(conn: Connection, f: EffortFilters, level: GearLevel, limit: int):
    m = t.effort_monthly
    key = m.c.geartype if level == GearLevel.geartype else m.c.geartype_parent
    fh = func.sum(m.c.fishing_hours)
    cols = [key, func.sum(m.c.hours), fh]
    if level == GearLevel.geartype:
        cols.append(func.min(m.c.geartype_parent))
    stmt = (
        select(*cols)
        .where(*effort_conditions(m, f))
        .group_by(key)
        .order_by(fh.desc(), key)
        .limit(limit)
    )
    return conn.execute(stmt).all()


def total_fishing_hours(conn: Connection, f: EffortFilters) -> float:
    m = t.effort_monthly
    stmt = select(func.coalesce(func.sum(m.c.fishing_hours), 0.0)).where(*effort_conditions(m, f))
    return conn.execute(stmt).scalar_one()
