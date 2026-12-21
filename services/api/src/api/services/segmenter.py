from api.languages_generated import SEGMENTERS
from binaryalign.tokenization import Segmenter
from binaryalign.tokenization.japanese import JapaneseSurface
from binaryalign.tokenization.korean import KoreanSurface
from binaryalign.tokenization.arabic import ArabicSurface


# Load each spaCy model on its first request / reuse it for that language.
_SURFACES = {
    "arabic": ArabicSurface,
    "korean": KoreanSurface,
    "japanese": JapaneseSurface,
}
_segmenters: dict[str, Segmenter] = {}


def get_segmenter(lang: str) -> Segmenter:
    if lang not in _segmenters:
        engine = SEGMENTERS[lang]
        _segmenters[lang] = (
            Segmenter(lang) if engine == "spacy" else _SURFACES[engine]()
        )
    return _segmenters[lang]
