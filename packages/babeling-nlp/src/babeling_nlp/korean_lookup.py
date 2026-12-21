"""Analyze a private NFC copy of the passage. Reader indices always address the original."""
from bisect import bisect_right
from dataclasses import dataclass
from functools import lru_cache
import re
from threading import Lock
from unicodedata import normalize

from . import arabic_lookup, define

_LOCK = Lock()
_FINALS = str.maketrans("ᆫᆯᆷᆸᆺ", "ㄴㄹㅁㅂㅅ")
_POS = {
    "NNG": "NOUN", "NNB": "NOUN", "NNP": "PROPN", "NP": "PRON", "NR": "NUM",
    "VV": "VERB", "VA": "ADJ", "VX": "AUX", "VCP": "AUX", "VCN": "ADJ",
    "MAG": "ADV", "MAJ": "CCONJ", "MM": "DET", "IC": "INTJ",
    "XSV": "VERB", "XSA": "ADJ", "XSM": "ADV",
}


@lru_cache(maxsize=1)
def _kiwi():
    from kiwipiepy import Kiwi
    return Kiwi(num_workers=1)


@dataclass(frozen=True)
class Analysis:
    pos: str = ""
    lemma: str = ""
    parts: tuple[str, ...] = ()

    @property
    def tag(self):
        return self.pos, self.lemma


def _head(tokens):
    # Contracted endings can overlap the preceding stem in the surface text.
    # Build from the analyzer's underlying forms, never by chopping characters.
    stem = pos = ""
    for index, token in enumerate(tokens):
        tag = token.tag.split("-")[0]
        if tag.startswith(("J", "E")) or (stem and tag in {"VCP", "VX"}):
            # An unspaced clause must not masquerade as its first noun.
            if any(t.tag.split("-")[0] in {"VV", "VA", "NNG", "NNP", "NP"}
                   for t in tokens[index + 1:]):
                return Analysis()
            break
        if tag == "XSN" and token.form == "들":
            break
        if tag in {"XPN", "XR", "XSN", "SL", "SH", "SN"} or tag in _POS:
            stem += token.form
            pos = _POS.get(tag, pos)
        else:
            return Analysis()
    if not stem or not pos:
        return Analysis()
    # Kiwi can emit 오시/VV or 오/VV + 시/EP for the same honorific.
    # A general 시 suffix rule would corrupt lexical stems such as 마시다.
    if stem == "오시" and pos == "VERB" and tokens[0].form == "오시":
        return Analysis("VERB", "오다", ("오", "시", *(t.form.translate(_FINALS) for t in tokens[1:])))
    if pos in {"VERB", "ADJ", "AUX"}:
        stem += "다"
    # Display unattached final consonants using standalone Hangul letters.
    return Analysis(pos, stem, tuple(t.form.translate(_FINALS) for t in tokens))


def analyze(words, spaces):
    starts, ends, chunks = [], [], []
    cursor = 0
    for word, gap in zip(words, spaces, strict=True):
        normalized = normalize("NFC", word)
        starts.append(cursor)
        cursor += len(normalized)
        ends.append(cursor)
        # Limit redundant whitespace without crossing sentence/paragraph boundaries.
        separator = "\n" if "\n" in gap else " " if gap else ""
        chunks.extend((normalized, separator))
        cursor += len(separator)
    text = "".join(chunks)
    groups = [[] for _ in words]
    if re.search("[가-힣]", text):
        with _LOCK:
            tokens = _kiwi().tokenize(text)
        for token in tokens:
            index = bisect_right(starts, token.start) - 1
            if index >= 0 and token.start + token.len <= ends[index]:
                groups[index].append(token)
    return [_head(group) for group in groups]


def candidates(fetch, form, lang, tag):
    """Share morphology between click previews and annotation candidates."""
    lemma = tag[1]
    form = normalize("NFC", form.replace("’", "'"))
    if lang == "ar":
        keys = arabic_lookup.keys(form)
    else:
        keys = (lemma, form) if lemma else (form,)
    entries = []
    seen = set()
    for key in dict.fromkeys(keys):
        for entry in fetch(key):
            identity = entry["lemma"], entry["pos"], entry["gloss_lang"]
            if identity in seen:
                continue
            seen.add(identity)
            if key != form:
                entry = dict(entry, direct=False, form_ipa=None)
            entries.append(entry)
    return entries
