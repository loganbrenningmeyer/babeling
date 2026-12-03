from fastapi import APIRouter

from api.schemas.align import AlignRequest, AlignResponse
from api.services.aligner import align_reader


router = APIRouter(prefix="/align", tags=["align"])


@router.post("", response_model_by_alias=False)
def align(req: AlignRequest) -> AlignResponse:
    # The reader service adds the same highlight rules to local and Modal results.
    return align_reader(req)
