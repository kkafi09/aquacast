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
        avail_years = repo.available_years(conn)
        last_month = repo.last_observed_month(conn)
        gv = repo.latest_version_kind(conn, "gold")
        mv = repo.latest_version_kind(conn, "ml")
        flags = repo.flags(conn)
        gears = repo.geartypes(conn)
        run = repo.current_run(conn)
        predictions = None
        if run:
            run_id, selected_model, cfg = run
            cfg_dict = cfg if isinstance(cfg, dict) else {}
            cfg_meta = cfg_dict.get("meta") if isinstance(cfg_dict.get("meta"), dict) else {}
            cfg_params = cfg_dict.get("params") if isinstance(cfg_dict.get("params"), dict) else {}
            first, last, forecast = repo.prediction_months(conn, run_id)
            pub_cells = repo.published_cell_count(conn, run_id)
            n_active = cfg_meta.get("n_active_cells")
            max_pub = cfg_meta.get("max_publish_cells") or cfg_params.get("max_publish_cells")
            predictions = PredictionsMeta(
                run_id=run_id,
                selected_model=selected_model,
                first_month=first,
                last_month=last,
                forecast_month=forecast,
                provisional_from_year=PROVISIONAL_FROM_YEAR,
                n_active_cells=int(n_active) if n_active is not None else None,
                max_publish_cells=int(max_pub) if max_pub is not None else None,
                published_cell_count=pub_cells,
            )
    return MetaResponse(
        data_version=cache.version,
        gold_version=int(gv[0]) if gv else None,
        gold_published_at=gv[2] if gv else None,
        last_observed_month=last_month,
        ml_version=int(mv[0]) if mv else None,
        ml_source_gold_version=int(mv[3]) if (mv and mv[3] is not None) else None,
        available_years=avail_years,
        years=YearBounds(min=lo, max=hi) if lo is not None else None,
        flags=[FlagOption(flag=f, flag_group=g) for f, g in flags],
        geartypes=[GeartypeOption(geartype=g, geartype_parent=p) for g, p in gears],
        predictions=predictions,
    )


def get_meta() -> MetaResponse:
    return cache.get_or_set(("meta",), _build)
