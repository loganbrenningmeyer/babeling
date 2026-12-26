"""Japanese pronunciation experiments. Offsets refer to the unchanged string, never reader token IDs."""

from __future__ import annotations

import re
from functools import lru_cache

COUNTER = re.compile(r"[一二三四五六七八九十百]+(?:日間|日目|日|人|時半|時|分|つ)")
RISK = re.compile(
    r"[一二三四五六七八九十百]+(?:日目?|分|人|つ|時半?)|方|空|何|開けて|行って|行い"
)


@lru_cache(maxsize=1)
def tokenizer():
    from sudachipy import dictionary

    return dictionary.Dictionary().tokenizer()


def chunks(text):
    """Locate potential readings without modifying Japanese reader tokens."""
    out = []
    skip = 0
    for m in tokenizer().tokenize(text):
        a = m.begin()
        if a < skip or not re.search("[一-龯々ァ-ヶ]", m.surface()):
            continue
        num = COUNTER.match(text, a)
        # Don't cut a longer word such as 一部分 or 一人前 inside a token.
        end = max(m.end(), num.end()) if num else m.end()
        if m.part_of_speech()[0] == "動詞" and text[end : end + 1] == "て":
            end += 1
        skip = end
        out.append([a, end, text[a:end]])
    return out


def kana(text, katakana=False):
    a, b, delta = ("ぁ", "ゖ", 96) if katakana else ("ァ", "ヶ", -96)
    return "".join(chr(ord(c) + delta) if a <= c <= b else c for c in text)


def check_reading(value):
    if not re.fullmatch("[ぁ-ゖー]+", value) or value.startswith("ー"):
        raise ValueError("Expected a kana reading")


def prepare_reading(text, spans, response):
    """Reject incomplete/shifted edits. A matching pair of readings can still be linguistically wrong."""
    full, *readings = response.split("|")
    check_reading(full)
    if len(readings) != len(spans):
        raise ValueError("Reading count mismatch")
    edits = []
    last = 0
    cursor = 0
    for (a, b, word), reading in zip(spans, readings, strict=True):
        check_reading(reading)
        if (
            not last <= a < b <= len(text)
            or text[a:b] != word
            or len(reading) > 6 * len(word) + 2
        ):
            raise ValueError("Invalid pronunciation span")
        last = b
        pos = full.find(reading, cursor)
        if pos < 0:
            raise ValueError("Span reading missing or out of order in full reading")
        cursor = pos + len(reading)
        default = kana("".join(m.reading_form() for m in tokenizer().tokenize(word)))
        if re.search("[一-龯]", word) and (default != reading or RISK.fullmatch(word)):
            edits.append((a, b, reading))

    def prompt(katakana):
        t = text
        for a, b, reading in reversed(edits):
            t = t[:a] + kana(reading, katakana) + t[b:]
        return t

    return {
        "full": full,
        "reads": readings,
        "edits": edits,
        "hiragana": prompt(False),
        "katakana": prompt(True),
    }


def word_key(voice_id, reference_hash, surface, reading):
    check_reading(reading)
    return ("ja", voice_id, reference_hash, surface, reading)
