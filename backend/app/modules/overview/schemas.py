from pydantic import BaseModel


class TopItem(BaseModel):
    name: str
    fishing_hours: float


class OverviewResponse(BaseModel):
    total_fishing_hours: float
    total_hours: float
    fishing_ratio: float | None
    active_flag_count: int
    top_flag: TopItem | None
    top_geartype: TopItem | None
