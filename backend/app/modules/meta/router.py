from fastapi import APIRouter

from app.modules.meta import service
from app.modules.meta.schemas import MetaResponse

router = APIRouter(prefix="/api", tags=["meta"])


@router.get("/meta", response_model=MetaResponse, operation_id="getMeta")
def get_meta() -> MetaResponse:
    return service.get_meta()
