from datetime import date

from app.modules.predictions import repository as repo
from app.modules.predictions.constants import PROVISIONAL_FROM_YEAR
from app.modules.predictions.schemas import (
    CellGroup,
    ImportanceItem,
    ImportanceMethod,
    ImportanceResponse,
    ModelInfo,
    ModelMetric,
    ModelSeries,
    ModelsResponse,
    PredictionCell,
    PredictionMapResponse,
    RunInfo,
    SeriesPoint,
    SeriesResponse,
)
from app.shared.cache import cache
from app.shared.db import read_conn
from app.shared.errors import NotFoundError, ValidationError
from app.shared.grid import choose_step
from app.shared.params import BBox

# block sizes in tenths of a degree (0.1 .. 20 deg)
STEPS = [1, 2, 5, 10, 20, 50, 100, 200]


def _provisional(split: str | None, month: date | None) -> bool:
    if split in ("extra", "forecast"):
        return True
    return month is not None and month.year >= PROVISIONAL_FROM_YEAR


def _check_model(known: dict[str, bool], model: str | None) -> None:
    if model is not None and model not in known:
        raise NotFoundError(f"model '{model}' not found in current run")


def _run_info(row) -> RunInfo:
    return RunInfo(
        run_id=row[0],
        created_at=row[1],
        selected_model=row[2],
        source_version=row[3],
        split=row[4],
        config=row[5],
    )


def get_models(split: str | None) -> ModelsResponse:
    def build() -> ModelsResponse:
        with read_conn() as conn:
            run = repo.current_run(conn)
            if run is None:
                return ModelsResponse(run=None, models=[])
            rows = repo.metrics(conn, run[0], split)
        models: dict[str, ModelInfo] = {}
        for model, is_base, sp, scope, value, n, *vals in rows:
            info = models.setdefault(
                model,
                ModelInfo(
                    model=model,
                    is_baseline=is_base,
                    is_selected=model == run[2],
                    metrics=[],
                ),
            )
            mae, rmse, r2, mae_log, rmse_log, r2_log = vals
            info.metrics.append(
                ModelMetric(
                    split=sp,
                    scope=scope,
                    scope_value=value,
                    n=n,
                    mae=mae,
                    rmse=rmse,
                    r2=r2,
                    mae_log=mae_log,
                    rmse_log=rmse_log,
                    r2_log=r2_log,
                )
            )
        return ModelsResponse(run=_run_info(run), models=list(models.values()))

    return cache.get_or_set(("pred.models", split), build)


def get_series(
    model: str | None,
    cell_group: CellGroup,
    month_from: date | None,
    month_to: date | None,
) -> SeriesResponse:
    if month_from and month_to and month_from > month_to:
        raise ValidationError("month_from must be <= month_to")

    def build() -> SeriesResponse:
        with read_conn() as conn:
            run = repo.current_run(conn)
            if run is None:
                return SeriesResponse(
                    run_id=None,
                    cell_group=cell_group,
                    provisional_from_year=PROVISIONAL_FROM_YEAR,
                    series=[],
                )
            known = repo.model_flags(conn, run[0])
            _check_model(known, model)
            rows = repo.series(conn, run[0], model, cell_group.value, month_from, month_to)
        by_model: dict[str, ModelSeries] = {}
        for name, month, sp, n_cells, actual, predicted in rows:
            ms = by_model.setdefault(
                name,
                ModelSeries(
                    model=name,
                    is_baseline=known.get(name, False),
                    is_selected=name == run[2],
                    points=[],
                ),
            )
            ms.points.append(
                SeriesPoint(
                    month=month,
                    split=sp,
                    n_cells=n_cells,
                    actual=actual,
                    predicted=predicted,
                    provisional=_provisional(sp, month),
                )
            )
        return SeriesResponse(
            run_id=run[0],
            cell_group=cell_group,
            provisional_from_year=PROVISIONAL_FROM_YEAR,
            series=list(by_model.values()),
        )

    return cache.get_or_set(("pred.series", model, cell_group, month_from, month_to), build)


def _empty_map(
    run_id: str | None,
    model: str | None,
    month: date | None,
    max_cells: int,
    forecast: bool,
) -> PredictionMapResponse:
    return PredictionMapResponse(
        run_id=run_id,
        model=model,
        month=month,
        split=None,
        provisional=forecast,
        is_forecast=forecast,
        resolution_deg=0.1,
        max_cells=max_cells,
        cell_count=0,
        truncated=False,
        cells=[],
    )


def _cell_map(
    month: date | None,
    model: str | None,
    bbox: BBox | None,
    max_cells: int,
    forecast_only: bool,
) -> PredictionMapResponse:
    with read_conn() as conn:
        run = repo.current_run(conn)
        if run is None:
            return _empty_map(None, None, month, max_cells, forecast_only)
        run_id, selected = run[0], run[2]
        if model is not None and model != selected:
            raise NotFoundError(f"cell predictions exist only for the selected model '{selected}'")
        if month is None:
            month = repo.latest_forecast_month(conn, run_id)
            if month is None:
                return _empty_map(run_id, selected, None, max_cells, forecast_only)
        split = repo.month_split(conn, run_id, month, forecast_only)
        if split is None:
            return _empty_map(run_id, selected, month, max_cells, forecast_only)
        step = choose_step(
            STEPS,
            max_cells,
            lambda s: repo.count_cells(conn, run_id, month, split, bbox, s),
        )
        truncated = step is None
        step = step or STEPS[-1]
        rows = repo.cells(conn, run_id, month, split, bbox, step, max_cells)
    return PredictionMapResponse(
        run_id=run_id,
        model=selected,
        month=month,
        split=split,
        provisional=_provisional(split, month),
        is_forecast=split == "forecast",
        resolution_deg=step / 10,
        max_cells=max_cells,
        cell_count=len(rows),
        truncated=truncated,
        cells=[
            PredictionCell(lat=la / 10, lon=lo / 10, actual=a, predicted=p, error=e)
            for la, lo, a, p, e in rows
        ],
    )


def get_map(
    month: date, model: str | None, bbox: BBox | None, max_cells: int
) -> PredictionMapResponse:
    month = month.replace(day=1)
    return cache.get_or_set(
        ("pred.map", month, model, bbox, max_cells),
        lambda: _cell_map(month, model, bbox, max_cells, False),
    )


def get_forecast(month: date | None, bbox: BBox | None, max_cells: int) -> PredictionMapResponse:
    month = month.replace(day=1) if month else None
    return cache.get_or_set(
        ("pred.forecast", month, bbox, max_cells),
        lambda: _cell_map(month, None, bbox, max_cells, True),
    )


def get_importance(
    model: str | None, method: ImportanceMethod | None, limit: int
) -> ImportanceResponse:
    def build() -> ImportanceResponse:
        with read_conn() as conn:
            run = repo.current_run(conn)
            if run is None:
                return ImportanceResponse(run_id=None, model=None, items=[])
            known = repo.model_flags(conn, run[0])
            _check_model(known, model)
            name = model or run[2]
            if name is None:
                return ImportanceResponse(run_id=run[0], model=None, items=[])
            selected_method = method.value if method else None
            if selected_method is None:
                available = set(repo.importance_methods(conn, run[0], name))
                for preferred in ("gain", "coef", "permutation"):
                    if preferred in available:
                        selected_method = preferred
                        break
            rows = repo.importance(conn, run[0], name, selected_method, limit)
        return ImportanceResponse(
            run_id=run[0],
            model=name,
            items=[ImportanceItem(feature=f, importance=i, method=m) for f, i, m in rows],
        )

    return cache.get_or_set(("pred.importance", model, method, limit), build)
