from fastapi import APIRouter, Depends

from api.database.auth import get_current_clerk_user_id
from api.routes.arabic import check_arabic_pair
from api.schemas.align import AlignRequest, AlignResponse
from api.services.aligner import align_reader


router = APIRouter(dependencies=[Depends(get_current_clerk_user_id)], prefix="/align", tags=["align"])


@router.post("", response_model_by_alias=False)
def align(req: AlignRequest) -> AlignResponse:
    check_arabic_pair(req.src_lang, req.tgt_lang)
    return align_reader(req)
