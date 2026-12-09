from sqlalchemy import Connection, Float, Integer, cast, func, select

from app.shared import tables as t
from app.shared.params import BBox


def _conditions(year: int, geartype: str | None, bbox: BBox | None) -> list:
    g = t.effort_grid
    conds = [g.c.year == year]
    if geartype is not None:
        conds.append(g.c.geartype == geartype)
    if bbox is not None:
        conds += [
            g.c.cell_lat >= int(bbox.min_lat // 1),
            g.c.cell_lat <= bbox.max_lat,
            g.c.cell_lon >= int(bbox.min_lon // 1),
            g.c.cell_lon <= bbox.max_lon,
        ]
    return conds


def _block(col, step: int):
    return cast(func.floor(cast(col, Float) / step) * step, Integer)


def _aggregated(year: int, geartype: str | None, bbox: BBox | None, step: int):
    g = t.effort_grid
    lat = _block(g.c.cell_lat, step).label("lat")
    lon = _block(g.c.cell_lon, step).label("lon")
    return (
        select(
            lat,
            lon,
            func.sum(g.c.hours).label("hours"),
            func.sum(g.c.fishing_hours).label("fishing_hours"),
        )
        .where(*_conditions(year, geartype, bbox))
        .group_by(lat, lon)
    )


def count_cells(
    conn: Connection, year: int, geartype: str | None, bbox: BBox | None, step: int
) -> int:
    sub = _aggregated(year, geartype, bbox, step).subquery()
    return conn.execute(select(func.count()).select_from(sub)).scalar_one()


def cells(
    conn: Connection,
    year: int,
    geartype: str | None,
    bbox: BBox | None,
    step: int,
    limit: int,
):
    sub = _aggregated(year, geartype, bbox, step).subquery()
    stmt = (
        select(sub.c.lat, sub.c.lon, sub.c.hours, sub.c.fishing_hours)
        .order_by(sub.c.fishing_hours.desc(), sub.c.lat, sub.c.lon)
        .limit(limit)
    )
    return conn.execute(stmt).all()
