from fastapi import APIRouter

from api.schemas.align import AlignRequest, AlignResponse
from api.services.aligner import align_reader


router = APIRouter(prefix="/align", tags=["align"])


@router.post("", response_model_by_alias=False)
def align(req: AlignRequest) -> AlignResponse:
    return align_reader(req)
