from fastapi import APIRouter

from api.schemas.translate import TranslateRequest, TranslateResponse

from api.services.translation_pipeline import run_translation_pipeline


router = APIRouter(prefix="/translate", tags=["translate"])

@router.post("")
def translate(req: TranslateRequest) -> TranslateResponse:
    # Keep paragraph / sentence IDs for the word-alignment request that follows.
    return run_translation_pipeline(req.source_text, req.src_lang, req.tgt_lang)
