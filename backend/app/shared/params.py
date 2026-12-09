from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, Query

from app.shared.errors import ValidationError

Year = Annotated[int | None, Query(ge=1900, le=2100)]


@dataclass(frozen=True)
class YearRange:
    year_from: int | None = None
    year_to: int | None = None

    def validate(self) -> None:
        if (
            self.year_from is not None
            and self.year_to is not None
            and self.year_from > self.year_to
        ):
            raise ValidationError("year_from must be <= year_to")


@dataclass(frozen=True)
class EffortFilters(YearRange):
    flag: str | None = None
    geartype: str | None = None


@dataclass(frozen=True)
class BBox:
    min_lon: float
    min_lat: float
    max_lon: float
    max_lat: float


def year_range(year_from: Year = None, year_to: Year = None) -> YearRange:
    return YearRange(year_from, year_to)


def effort_filters(
    year_from: Year = None,
    year_to: Year = None,
    flag: Annotated[str | None, Query(min_length=1, max_length=64)] = None,
    geartype: Annotated[str | None, Query(min_length=1, max_length=64)] = None,
) -> EffortFilters:
    return EffortFilters(year_from, year_to, flag, geartype)


def parse_bbox(
    bbox: Annotated[
        str | None,
        Query(description="min_lon,min_lat,max_lon,max_lat in degrees"),
    ] = None,
) -> BBox | None:
    if bbox is None:
        return None
    try:
        a, b, c, d = (float(x) for x in bbox.split(","))
    except ValueError:
        raise ValidationError(
            "bbox must be four numbers: min_lon,min_lat,max_lon,max_lat"
        ) from None
    if not (-180 <= a < c <= 180 and -90 <= b < d <= 90):
        raise ValidationError("bbox out of range or min >= max (lon -180..180, lat -90..90)")
    return BBox(a, b, c, d)


YearRangeDep = Annotated[YearRange, Depends(year_range)]
EffortFiltersDep = Annotated[EffortFilters, Depends(effort_filters)]
BBoxDep = Annotated[BBox | None, Depends(parse_bbox)]
