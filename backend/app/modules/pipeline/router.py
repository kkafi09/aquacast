from fastapi import APIRouter

from app.modules.pipeline import service
from app.modules.pipeline.schemas import PipelineReportResponse, PipelineStatusResponse

router = APIRouter(prefix="/api/pipeline", tags=["pipeline"])


@router.get("/report", response_model=PipelineReportResponse, operation_id="getPipelineReport")
def get_report() -> PipelineReportResponse:
    return service.get_report()


@router.get("/status", response_model=PipelineStatusResponse, operation_id="getPipelineStatus")
def get_status() -> PipelineStatusResponse:
    return service.get_status()
