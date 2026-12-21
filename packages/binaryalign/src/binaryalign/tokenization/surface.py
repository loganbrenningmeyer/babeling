"""Lossless reader tokens shared by rule-based segmenters."""

from dataclasses import dataclass
from spacy.tokens import Doc


@dataclass(frozen=True)
class Surface:
    """Offsets are Python character offsets, end exclusive. Gaps belong to the source."""

    text: str
    spans: tuple[tuple[int, int], ...]

    @property
    def leading(self) -> str:
        return self.text[: self.spans[0][0]] if self.spans else self.text

    def arrays(self) -> tuple[list[str], list[str]]:
        words, spaces = [], []
        for i, (start, end) in enumerate(self.spans):
            following = (
                self.spans[i + 1][0] if i + 1 < len(self.spans) else len(self.text)
            )
            words.append(self.text[start:end])
            spaces.append(self.text[end:following])
        return words, spaces


class SurfaceTokenizer:
    """Keep direct spaCy callers on the same offsets, even with non-ASCII gaps."""

    def __init__(self, vocab, tokenize, sentences):
        self.vocab = vocab
        self.tokenize = tokenize
        self.sentences = sentences

    def __call__(self, text):
        tokens = self.tokenize(text)
        starts = {i for i, _ in self.sentences(tokens).spans}
        words, spaces, boundaries = [], [], []
        if tokens.leading:
            words.append(tokens.leading)
            spaces.append(False)
            boundaries.append(True)
        for (i, _), word, gap in zip(tokens.spans, *tokens.arrays()):
            words.append(word)
            spaces.append(gap == " ")
            boundaries.append(
                i in starts and (not tokens.leading or i != tokens.spans[0][0])
            )
            if gap and gap != " ":
                words.append(gap)
                spaces.append(False)
                boundaries.append(False)
        return Doc(self.vocab, words=words, spaces=spaces, sent_starts=boundaries)
