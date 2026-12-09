from pydantic import BaseModel


class GridCell(BaseModel):
    lat: float
    lon: float
    hours: float
    fishing_hours: float


class GridResponse(BaseModel):
    year: int
    geartype: str | None
    resolution_deg: int
    max_cells: int
    cell_count: int
    truncated: bool
    cells: list[GridCell]
