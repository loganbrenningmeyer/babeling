"""Korean reading units. Never normalize the source or detach grammatical endings."""

import regex as re
import spacy

from .segmenter import Segmenter
from .surface import Surface, SurfaceTokenizer

_TOKEN = re.compile(
    r"""
    \s++ | BBLMATH\d+X
    | (?i:https?://|www\.)[^\s<>"“”「」]+[\w/\#=]
    | [\w.+-]{1,64}@[\w.-]{1,253}\.[a-zA-Z]+
    | (?:[A-Za-z0-9-]{1,63}\.){1,8}(?i:com|org|net|edu|kr|io)(?![a-zA-Z])\p{Hangul}*
    | [0-9\#*]\ufe0f?\u20e3
    | (?:[A-Za-z]\.){2,}\p{Hangul}* | (?i:Dr|Prof|Mr|Mrs|Ms)\.
    | (?:[\#@])?[\p{L}\d][\p{L}\p{M}\d_]*
        (?: (?<=\d)[.,:/-]\d+[\p{L}\p{M}\d_]*
          | [-‐‑’'](?=[\p{L}\d])[\p{L}\p{M}\d_]+ )*
    | \.{2,} | \X
""",
    re.VERBOSE | re.VERSION1,
)
_CLOSE = set("”’」』》〉】〕»)]}")
_END = set(".!?。！？؟")
_REPORT = re.compile(r"^(?:라(?:고|며|는|던|니)|이(?:라고|라며|라는)|하고|하며|고$)")
_BREAK = re.compile(r"\n[^\S\n]*\n|\u2029")


def _tokens(text):
    return Surface(
        text, tuple(m.span() for m in _TOKEN.finditer(text) if not m[0].isspace())
    )


def _internal_period(words, gaps, i):
    prev = words[i - 1]
    following = words[i + 1]
    if re.fullmatch("[A-Z]", prev):
        return i > 1 and following.isalpha() and "\n" not in gaps[i]
    if not prev.isdecimal():
        return False
    if (i == 1 or "\n" in gaps[i - 2]) and len(prev) <= 3:
        return True  # numbered list
    if "\n" in gaps[i]:
        return False
    # Spaced numeric dates are common in Korean notices.
    if len(prev) == 4 and following.isdecimal():
        return True
    if i >= 3 and words[i - 2] == "." and re.fullmatch(r"\d{4}", words[i - 3]):
        return following.isdecimal()
    return (
        i >= 5 and words[i - 2] == words[i - 4] == "."
        and words[i - 3].isdecimal() and bool(re.fullmatch(r"\d{4}", words[i - 5]))
        and (
            following in {"오전", "오후", "("} or following[:1].isdigit()
            or (not gaps[i] and following.startswith(("부터", "까지", "이다", "입니다", "에")))
        )
    )


def _sentences(surface):
    words, gaps = surface.arrays()
    start = i = 0
    spans = []
    n = len(words)
    while i < n:
        w = words[i]
        j = i + 1
        end = w in _END or (
            w in ("…", "...") and (bool(gaps[i]) or (j < n and words[j] in _CLOSE))
        )
        if w == "." and 0 < i < n - 1 and _internal_period(words, gaps, i):
            end = False
        if end:
            while (
                j < n
                and not gaps[j - 1]
                and (
                    words[j] in _CLOSE | _END
                    or words[j] in ('"', "'", "…", "...")
                    or re.match(r"\p{Extended_Pictographic}", words[j])
                )
            ):
                j += 1
            if (
                j < n
                and not gaps[j - 1]
                and words[j] == "["
                and j + 2 < n
                and words[j + 1].isdecimal()
                and words[j + 2] == "]"
            ):
                j += 3
            if j < n and "\n" not in gaps[j - 1]:
                if words[j] in {",", ";", "，"} or (
                    words[j - 1] in _CLOSE | {'"', "'"} and _REPORT.match(words[j])
                ):
                    end = False
        if j < n and "\n" in gaps[j - 1]:
            end = (
                end
                or bool(_BREAK.search(gaps[j - 1]))
                or words[j] in {"-", "•", "—"}
                or (words[j].isdecimal() and words[j + 1 : j + 2] in (["."], [")"]))
            )
        if end or j == n:
            spans.append((surface.spans[start][0], surface.spans[j - 1][1]))
            start = j
        i = j
    return Surface(surface.text, tuple(spans))


class KoreanSurface(Segmenter):
    def __init__(self):
        # The multilingual blank vocabulary avoids spaCy's optional MeCab tokenizer.
        self.nlp = spacy.blank("xx")
        self.nlp.tokenizer = SurfaceTokenizer(self.nlp.vocab, _tokens, _sentences)

    def token_surface(self, text):
        return _tokens(text)

    def sentence_surface(self, text):
        return _sentences(_tokens(text))

    def tokenize_with_spaces(self, text):
        return self.token_surface(text).arrays()

    @staticmethod
    def split_sents_punct(text):
        return _sentences(_tokens(text)).arrays()[0]

    def split_sents(self, text):
        return self.split_sents_punct(text)
