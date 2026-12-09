from enum import StrEnum

from pydantic import BaseModel


class GearLevel(StrEnum):
    geartype = "geartype"
    geartype_parent = "geartype_parent"


class GearShare(BaseModel):
    name: str
    parent: str | None
    hours: float
    fishing_hours: float
    fishing_ratio: float | None
    share: float | None


class GearDistributionResponse(BaseModel):
    level: GearLevel
    total_fishing_hours: float
    items: list[GearShare]
