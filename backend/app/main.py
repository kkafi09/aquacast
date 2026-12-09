from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from app.config import get_settings
from app.modules.flags.router import router as flags_router
from app.modules.gears.router import router as gears_router
from app.modules.map.router import router as map_router
from app.modules.meta.router import router as meta_router
from app.modules.overview.router import router as overview_router
from app.modules.pipeline.router import router as pipeline_router
from app.modules.predictions.router import router as predictions_router
from app.modules.trends.router import router as trends_router
from app.shared import db
from app.shared.errors import ErrorResponse, install_error_handlers


class HealthResponse(BaseModel):
    status: str
    database: str


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    yield
    db.dispose_engine()


def create_app() -> FastAPI:
    app = FastAPI(
        title="Mancing Analytics API",
        version="1.0.0",
        description="Read-only analytics over the gold, ml and ops schemas.",
        lifespan=lifespan,
        responses={
            404: {"model": ErrorResponse},
            422: {"model": ErrorResponse},
            500: {"model": ErrorResponse},
            503: {"model": ErrorResponse},
        },
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=get_settings().cors_origin_list,
        allow_methods=["GET"],
        allow_headers=["*"],
    )
    install_error_handlers(app)

    @app.get(
        "/health",
        response_model=HealthResponse,
        operation_id="getHealth",
        tags=["health"],
    )
    def health() -> HealthResponse:
        db.ping()
        return HealthResponse(status="ok", database="up")

    for r in (
        meta_router,
        overview_router,
        trends_router,
        flags_router,
        gears_router,
        map_router,
        predictions_router,
        pipeline_router,
    ):
        app.include_router(r)
    return app


app = create_app()
