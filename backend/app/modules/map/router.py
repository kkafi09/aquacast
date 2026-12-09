from typing import Annotated

from fastapi import APIRouter, Query

from app.modules.map import service
from app.modules.map.schemas import GridResponse
from app.shared.params import BBoxDep

router = APIRouter(prefix="/api/map", tags=["map"])


@router.get("/grid", response_model=GridResponse, operation_id="getMapGrid")
def get_grid(
    year: Annotated[int, Query(ge=1900, le=2100)],
    bbox: BBoxDep,
    geartype: Annotated[str | None, Query(min_length=1, max_length=64)] = None,
    max_cells: Annotated[int, Query(ge=100, le=20000)] = 5000,
) -> GridResponse:
    return service.get_grid(year, geartype, bbox, max_cells)
