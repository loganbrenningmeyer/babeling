"""Shared lexical units for catalog review. Never modify the stored edition."""

from functools import lru_cache
import re
from unicodedata import normalize

_JAPANESE = re.compile(r"[ぁ-ヺ一-鿿々ｦ-ﾟ]")
_ARABIC_MARKS = re.compile(r"[ـً-ٰٟ]")


@lru_cache(maxsize=4096)
def lexical_words(text):
    # Analysis only. Leave all source and translation offsets untouched.
    text = _ARABIC_MARKS.sub("", normalize("NFC", text)).casefold()
    if _JAPANESE.search(text):
        from binaryalign.tokenization.japanese import morphemes

        return tuple(
            word
            for a, b, _ in morphemes(text)
            for word in re.findall(r"[^\W_]+", text[a:b])
        )
    return tuple(re.findall(r"[^\W_]+", text))


# Require substantial prose in a distinctive script. A name, numeral or
# borrowed phrase alone is insufficient evidence to reject a translation.
_SCRIPT = {
    "ja": _JAPANESE,
    "ko": re.compile(r"[가-힣]"),
    "ar": re.compile(r"[ء-يٱ-ۓ]"),
}
_LATIN = re.compile(r"[a-zA-ZÀ-ÖØ-öø-ÿ]")


def wrong_direction(source, target, src, tgt):
    if src == tgt or (src not in _SCRIPT and tgt not in _SCRIPT):
        return False
    target = normalize("NFC", target)
    source_script = _SCRIPT.get(src, _LATIN)
    target_script = _SCRIPT.get(tgt, _LATIN)
    # Retained Latin names can occur inside otherwise untranslated prose.
    origin = len(source_script.findall(target))
    if target_script.search(target) and not (
        src in _SCRIPT
        and source == target
        and origin >= 0.7 * sum(c.isalpha() for c in target)
    ):
        return False
    if src == "ja" and not re.search(r"[ぁ-ヺ]", target):
        return False
    if origin < 18 or len(lexical_words(target)) < 5:
        return False
    if src in _SCRIPT:
        return True
    # Latin-script names and multilingual quotations may be intentional.
    # Use the source stop-word check for verbatim Latin text instead.
    return len(target_script.findall(source)) >= 12
