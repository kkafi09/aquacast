from app.modules.meta import repository as repo
from app.modules.meta.schemas import (
    FlagOption,
    GeartypeOption,
    MetaResponse,
    PredictionsMeta,
    YearBounds,
)
from app.modules.predictions.constants import PROVISIONAL_FROM_YEAR
from app.shared.cache import cache
from app.shared.db import read_conn


def _build() -> MetaResponse:
    with read_conn() as conn:
        lo, hi = repo.year_bounds(conn)
        flags = repo.flags(conn)
        gears = repo.geartypes(conn)
        run = repo.current_run(conn)
        predictions = None
        if run:
            first, last, forecast = repo.prediction_months(conn, run[0])
            predictions = PredictionsMeta(
                run_id=run[0],
                selected_model=run[1],
                first_month=first,
                last_month=last,
                forecast_month=forecast,
                provisional_from_year=PROVISIONAL_FROM_YEAR,
            )
    return MetaResponse(
        data_version=cache.version,
        years=YearBounds(min=lo, max=hi) if lo is not None else None,
        flags=[FlagOption(flag=f, flag_group=g) for f, g in flags],
        geartypes=[GeartypeOption(geartype=g, geartype_parent=p) for g, p in gears],
        predictions=predictions,
    )


def get_meta() -> MetaResponse:
    return cache.get_or_set(("meta",), _build)
