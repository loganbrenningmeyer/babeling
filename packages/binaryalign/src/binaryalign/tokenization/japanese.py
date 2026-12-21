"""Japanese reader tokens and dictionary data share original character offsets."""

from functools import lru_cache
from threading import local
import regex as re
import spacy

from .segmenter import Segmenter
from .surface import Surface, SurfaceTokenizer

_state = local()
_SPECIAL = re.compile(
    r"BBLMATH\d+X|https?://[^\s「」。、！？<>]+[a-zA-Z0-9/]|[a-zA-Z0-9_.+-]{1,64}@[a-zA-Z0-9.-]+\.[a-zA-Z]+"
)
_END = set("。！？!?．.")
_CLOSE = set('」』）】〉》”’)]"')
_CONTINUE = re.compile(r"と(?!ころで)|って|[、，,はがをにで]")
_INITIAL = re.compile(r"(?:[A-Z]|Dr|Mr|Mrs|Prof)\.\s*[A-Z]")


@lru_cache(maxsize=1)
def _dictionary():
    from sudachipy import dictionary

    return dictionary.Dictionary()


def morphemes(text):
    if not hasattr(_state, "tokenizer"):
        _state.tokenizer = _dictionary().tokenizer()
    start = 0
    # Bound Sudachi input bytes, preferring natural breaks for large pastes.
    while start < len(text):
        end = min(start + 10000, len(text))
        if end < len(text):
            cut = max(text.rfind(c, start, end) for c in "。！？\n ")
            if cut > start:
                end = cut + 1
            else:
                end = start + re.match(r"(?:\X){1,9000}", text[start:]).end()
        for item in _state.tokenizer.tokenize(text[start:end]):
            if item.end() > item.begin() and item.surface().strip():
                yield start + item.begin(), start + item.end(), item
        start = end


def _tokens(text):
    spans = []
    cursor = 0
    for match in _SPECIAL.finditer(text):
        spans.extend(
            (cursor + a, cursor + b)
            for a, b, _ in morphemes(text[cursor : match.start()])
        )
        spans.append(match.span())
        cursor = match.end()
    spans.extend((cursor + a, cursor + b) for a, b, _ in morphemes(text[cursor:]))
    return Surface(text, tuple(spans))


def _sentences(surface):
    text = surface.text
    spans = surface.spans
    start = i = 0
    result = []
    while i < len(spans):
        a, b = spans[i]
        w = text[a:b]
        i += 1
        end = w in _END
        if w == "." and i >= 2:
            prev = spans[i - 2][0]
            if _INITIAL.match(text, prev) or re.search(
                r"(?:[A-Z]\.){2,}$", text[max(0, b - 10) : b]
            ):
                end = False
        if end:
            closed = False
            while i < len(spans) and spans[i][0] == b:
                u, v = spans[i]
                if text[u:v] not in _CLOSE | _END:
                    break
                closed |= text[u:v] in _CLOSE
                b = v
                i += 1
            if closed and _CONTINUE.match(text, b):
                end = False
        if i == len(spans) or end or re.search(r"\n\s*\n", text[b : spans[i][0]]):
            result.append((spans[start][0], b))
            start = i
    return Surface(text, tuple(result))


class JapaneseSurface(Segmenter):
    sentence_gap = ""

    def __init__(self):
        self.nlp = spacy.blank("xx")
        self.nlp.tokenizer = SurfaceTokenizer(self.nlp.vocab, _tokens, _sentences)

    token_surface = staticmethod(_tokens)

    def tokenize_with_spaces(self, text):
        return _tokens(text).arrays()

    @staticmethod
    def split_sents_punct(text):
        return _sentences(_tokens(text)).arrays()[0]

    split_sents = split_sents_punct
