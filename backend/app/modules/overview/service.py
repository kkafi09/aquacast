from app.modules.overview import repository as repo
from app.modules.overview.schemas import OverviewResponse, TopItem
from app.shared.cache import cache
from app.shared.db import read_conn
from app.shared.params import EffortFilters
from app.shared.util import ratio


def _top(row) -> TopItem | None:
    return TopItem(name=row[0], fishing_hours=row[1]) if row else None


def get_overview(f: EffortFilters) -> OverviewResponse:
    f.validate()

    def build() -> OverviewResponse:
        with read_conn() as conn:
            hours, fishing, flags = repo.totals(conn, f)
            top_flag = repo.top_by(conn, f, "flag")
            top_gear = repo.top_by(conn, f, "geartype")
        return OverviewResponse(
            total_fishing_hours=fishing,
            total_hours=hours,
            fishing_ratio=ratio(fishing, hours),
            active_flag_count=flags,
            top_flag=_top(top_flag),
            top_geartype=_top(top_gear),
        )

    return cache.get_or_set(("overview", f), build)
