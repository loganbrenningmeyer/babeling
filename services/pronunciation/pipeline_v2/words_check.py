"""Find narration that left words out. Runs apart from synthesis."""

import re
import unicodedata
from difflib import SequenceMatcher


def normalized(lang, text):
    """Compare sounds and letters, not spelling conventions."""
    if lang == "ja":
        import pyopenjtalk

        # Transcripts choose their own kanji and kana, so compare readings.
        text = pyopenjtalk.g2p(text, kana=True)
    text = unicodedata.normalize("NFD", text.casefold())
    # Marks cover Arabic vowels, Portuguese accents and Japanese voicing.
    text = "".join(c for c in text if c.isalnum())
    if lang == "ar":
        text = text.translate(str.maketrans("ٱىة", "ايه", "ـ"))
    return text


# Longest tolerated gap, in normalized characters. Korean counts jamo after NFD.
GAP = {"ar": 14, "ja": 16, "ko": 24, "pt": 18}


def longest_gap(lang, expected, heard):
    """Longest stretch of expected text with nothing like it in the transcript."""
    a, b = normalized(lang, expected), normalized(lang, heard)
    worst = missing = 0
    for tag, i, j, k, m in SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if tag == "equal":
            # A stray match inside a skipped phrase must not reset the count.
            if j - i >= 4:
                missing = 0
            continue
        lost = (j - i) - (m - k)
        if lost > 0:
            missing += lost
            worst = max(worst, missing)
    return worst


# Speech recognition writes many spoken numbers as digits.
NUMBER = re.compile(r"\d+(?:[.,]\d{3}(?!\d))*")
SPELLER = {"ar": "ar", "ja": "ja", "ko": "ko", "pt": "pt_BR"}
KO_ONES = ["", "하나", "둘", "셋", "넷", "다섯", "여섯", "일곱", "여덟", "아홉"]
KO_TENS = ["", "열", "스물", "서른", "마흔", "쉰", "예순", "일흔", "여든", "아흔"]


def spellings(lang, number):
    """Ways a written number may have been read aloud."""
    from num2words import num2words

    digits = re.sub(r"\D", "", number)
    value, say = int(digits), SPELLER[lang]
    out = [num2words(value, lang=say)]
    if len(digits) > 1:
        out.append(" ".join(num2words(int(d), lang=say) for d in digits))
    if lang == "ko" and 0 < value < 100:
        native = KO_TENS[value // 10] + KO_ONES[value % 10]
        out.append(native)
        # Before a counter the last word shortens: 하나 becomes 한.
        for long, short in (("하나", "한"), ("둘", "두"), ("셋", "세"), ("넷", "네"), ("스물", "스무")):
            if native.endswith(long):
                out.append(native[: -len(long)] + short)
    return out


def as_spoken(lang, expected, heard):
    """Replace digits in a transcript with the closest spoken form in the script."""
    if not NUMBER.search(heard) or NUMBER.search(expected):
        return heard
    wanted = normalized(lang, expected)

    def distance(text):
        ratio = SequenceMatcher(None, wanted, normalized(lang, text), autojunk=False).ratio()
        return longest_gap(lang, expected, text), -ratio

    start = 0
    while match := NUMBER.search(heard, start):
        head, tail = heard[: match.start()], heard[match.end() :]
        word = min(spellings(lang, match[0]), key=lambda w: distance(f"{head} {w} {tail}"))
        heard = f"{head} {word} {tail}"
        start = len(head) + len(word) + 2
    return heard


def omitted(lang, expected, heard):
    heard = as_spoken(lang, expected, heard)
    size = len(normalized(lang, expected))
    # Short lines cannot lose a long stretch. Require most of them instead.
    limit = min(GAP[lang], max(3, size // 2))
    return longest_gap(lang, expected, heard) > limit
