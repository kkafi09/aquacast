from datetime import date, datetime

from pydantic import BaseModel


class FlagOption(BaseModel):
    flag: str
    flag_group: str


class GeartypeOption(BaseModel):
    geartype: str
    geartype_parent: str


class YearBounds(BaseModel):
    min: int
    max: int


class PredictionsMeta(BaseModel):
    run_id: str
    selected_model: str | None
    first_month: date | None
    last_month: date | None
    forecast_month: date | None
    provisional_from_year: int
    n_active_cells: int | None = None
    max_publish_cells: int | None = None
    published_cell_count: int | None = None


class MetaResponse(BaseModel):
    data_version: int | None
    gold_version: int | None = None
    gold_published_at: datetime | None = None
    last_observed_month: date | None = None
    ml_version: int | None = None
    ml_source_gold_version: int | None = None
    available_years: list[int] = []
    years: YearBounds | None
    flags: list[FlagOption]
    geartypes: list[GeartypeOption]
    predictions: PredictionsMeta | None
