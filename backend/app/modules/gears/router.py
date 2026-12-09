from typing import Annotated

from fastapi import APIRouter, Query

from app.modules.gears import service
from app.modules.gears.schemas import GearDistributionResponse, GearLevel
from app.shared.params import EffortFiltersDep

router = APIRouter(prefix="/api/gears", tags=["gears"])


@router.get(
    "/distribution",
    response_model=GearDistributionResponse,
    operation_id="getGearDistribution",
)
def get_distribution(
    filters: EffortFiltersDep,
    level: GearLevel = GearLevel.geartype,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
) -> GearDistributionResponse:
    return service.get_distribution(filters, level, limit)
