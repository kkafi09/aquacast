from app.modules.gears import repository as repo
from app.modules.gears.schemas import GearDistributionResponse, GearLevel, GearShare
from app.shared.cache import cache
from app.shared.db import read_conn
from app.shared.params import EffortFilters
from app.shared.util import ratio


def get_distribution(f: EffortFilters, level: GearLevel, limit: int) -> GearDistributionResponse:
    f.validate()

    def build() -> GearDistributionResponse:
        with read_conn() as conn:
            rows = repo.distribution(conn, f, level, limit)
            total = repo.total_fishing_hours(conn, f)
        return GearDistributionResponse(
            level=level,
            total_fishing_hours=total,
            items=[
                GearShare(
                    name=row[0],
                    parent=row[3] if len(row) > 3 else None,
                    hours=row[1],
                    fishing_hours=row[2],
                    fishing_ratio=ratio(row[2], row[1]),
                    share=ratio(row[2], total),
                )
                for row in rows
            ],
        )

    return cache.get_or_set(("gears.distribution", f, level, limit), build)
