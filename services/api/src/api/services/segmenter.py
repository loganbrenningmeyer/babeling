from binaryalign.tokenization import Segmenter
from binaryalign.tokenization.arabic import ArabicSurface


# Load each spaCy model on its first request / reuse it for that language.
_segmenters: dict[str, Segmenter] = {}

def get_segmenter(lang: str) -> Segmenter:
    if lang not in _segmenters:
        _segmenters[lang] = ArabicSurface() if lang == "ar" else Segmenter(lang)
    return _segmenters[lang]
