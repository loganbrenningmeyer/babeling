"""Read-only smoke test against the candidate via the real reader preview."""

from pathlib import Path
from unittest.mock import patch
from api import config
from api.routes.reader_dictionary import reader_preview, PreviewPage
from babeling_nlp import define

WORDS = {
    "pt": "livro",
    "en": "book",
    "es": "libro",
    "fr": "livre",
    "de": "Buch",
    "it": "libro",
    "ja": "本",
    "ko": "책",
    "ar": "كتاب",
}


def check():
    def pane(lang):
        return dict(words=[WORDS[lang]], spaces=[""])

    with patch.object(
        define, "DB_PATH", Path("work/portuguese-reader/v2/definitions.sqlite")
    ), patch.multiple(
        config,
        ARABIC_BETA=True,
        KOREAN_BETA=True,
        JAPANESE_BETA=True,
        PORTUGUESE_BETA=True,
    ):
        for lang in WORDS:
            if lang == "pt":
                continue
            for a, b in (("pt", lang), (lang, "pt")):
                page = PreviewPage(
                    study=pane(a), translation=pane(b), links={0: [0]}, groups={}
                )
                data = reader_preview(page, a, b)["words"][0]
                assert data and all(m["gloss_lang"] == b for m in data["meanings"]), (
                    a,
                    b,
                    data,
                )
                print(a, b, data["meanings"][0]["gloss"], flush=True)


if __name__ == "__main__":
    check()
