from fastapi import APIRouter

from app.modules.pipeline import service
from app.modules.pipeline.schemas import PipelineReportResponse

router = APIRouter(prefix="/api/pipeline", tags=["pipeline"])


@router.get("/report", response_model=PipelineReportResponse, operation_id="getPipelineReport")
def get_report() -> PipelineReportResponse:
    return service.get_report()
