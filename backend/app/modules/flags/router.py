from typing import Annotated

from fastapi import APIRouter, Query

from app.modules.flags import service
from app.modules.flags.schemas import FlagGroupBy, FlagRankingResponse
from app.shared.params import YearRangeDep

router = APIRouter(prefix="/api/flags", tags=["flags"])


@router.get("/ranking", response_model=FlagRankingResponse, operation_id="getFlagRanking")
def get_ranking(
    years: YearRangeDep,
    limit: Annotated[int, Query(ge=1, le=100)] = 10,
    group_by: FlagGroupBy = FlagGroupBy.flag,
) -> FlagRankingResponse:
    return service.get_ranking(years, group_by, limit)
