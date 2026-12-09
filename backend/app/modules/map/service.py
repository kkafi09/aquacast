from app.modules.map import repository as repo
from app.modules.map.schemas import GridCell, GridResponse
from app.shared.cache import cache
from app.shared.db import read_conn
from app.shared.grid import choose_step
from app.shared.params import BBox

STEPS = [1, 2, 3, 5, 10, 15, 30, 60]


def get_grid(year: int, geartype: str | None, bbox: BBox | None, max_cells: int) -> GridResponse:
    def build() -> GridResponse:
        with read_conn() as conn:
            step = choose_step(
                STEPS,
                max_cells,
                lambda s: repo.count_cells(conn, year, geartype, bbox, s),
            )
            truncated = step is None
            step = step or STEPS[-1]
            rows = repo.cells(conn, year, geartype, bbox, step, max_cells)
        return GridResponse(
            year=year,
            geartype=geartype,
            resolution_deg=step,
            max_cells=max_cells,
            cell_count=len(rows),
            truncated=truncated,
            cells=[GridCell(lat=la, lon=lo, hours=h, fishing_hours=fh) for la, lo, h, fh in rows],
        )

    return cache.get_or_set(("map.grid", year, geartype, bbox, max_cells), build)
