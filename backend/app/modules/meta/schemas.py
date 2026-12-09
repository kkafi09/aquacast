from datetime import date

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


class MetaResponse(BaseModel):
    data_version: int | None
    years: YearBounds | None
    flags: list[FlagOption]
    geartypes: list[GeartypeOption]
    predictions: PredictionsMeta | None
