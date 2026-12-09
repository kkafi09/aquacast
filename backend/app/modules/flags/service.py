from app.modules.flags import repository as repo
from app.modules.flags.schemas import FlagGroupBy, FlagRankingResponse, FlagRankItem
from app.shared.cache import cache
from app.shared.db import read_conn
from app.shared.params import YearRange
from app.shared.util import ratio


def get_ranking(f: YearRange, group_by: FlagGroupBy, limit: int) -> FlagRankingResponse:
    f.validate()

    def build() -> FlagRankingResponse:
        with read_conn() as conn:
            rows = repo.ranking(conn, f, group_by, limit)
            total = repo.total_fishing_hours(conn, f)
        return FlagRankingResponse(
            group_by=group_by,
            total_fishing_hours=total,
            items=[
                FlagRankItem(
                    rank=i,
                    name=row[0],
                    flag_group=row[3] if len(row) > 3 else row[0],
                    hours=row[1],
                    fishing_hours=row[2],
                    fishing_ratio=ratio(row[2], row[1]),
                    share=ratio(row[2], total),
                )
                for i, row in enumerate(rows, start=1)
            ],
        )

    return cache.get_or_set(("flags.ranking", f, group_by, limit), build)
