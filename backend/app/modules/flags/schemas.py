from enum import StrEnum

from pydantic import BaseModel


class FlagGroupBy(StrEnum):
    flag = "flag"
    flag_group = "flag_group"


class FlagRankItem(BaseModel):
    rank: int
    name: str
    flag_group: str | None
    hours: float
    fishing_hours: float
    fishing_ratio: float | None
    share: float | None


class FlagRankingResponse(BaseModel):
    group_by: FlagGroupBy
    total_fishing_hours: float
    items: list[FlagRankItem]
