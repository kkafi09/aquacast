from fastapi import APIRouter

from app.modules.overview import service
from app.modules.overview.schemas import OverviewResponse
from app.shared.params import EffortFiltersDep

router = APIRouter(prefix="/api", tags=["overview"])


@router.get("/overview", response_model=OverviewResponse, operation_id="getOverview")
def get_overview(filters: EffortFiltersDep) -> OverviewResponse:
    return service.get_overview(filters)
