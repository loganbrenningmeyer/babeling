from fastapi import APIRouter

from api.schemas.align import AlignRequest, AlignResponse
from api.services.aligner import align_reader


router = APIRouter(prefix="/align", tags=["align"])


@router.post("")
def align(req: AlignRequest) -> AlignResponse:
    return align_reader(req)
