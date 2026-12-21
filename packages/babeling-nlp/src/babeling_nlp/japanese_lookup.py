"""Recover lemma and surface reading only at exact reader token boundaries."""

from dataclasses import dataclass
from binaryalign.tokenization.japanese import morphemes

POS = {
    "動詞": "VERB",
    "名詞": "NOUN",
    "形容詞": "ADJ",
    "形状詞": "ADJ",
    "副詞": "ADV",
    "助動詞": "AUX",
    "助詞": "PART",
    "接続詞": "CCONJ",
    "代名詞": "PRON",
    "連体詞": "DET",
    "感動詞": "INTJ",
}


@dataclass(frozen=True)
class Analysis:
    tag: tuple = ("", "")
    reading: str = ""

    @property
    def lemma(self):
        return self.tag[1]


def analyze(words, spaces):
    offsets = {}
    segments = []
    index = 0
    for i, (word, gap) in enumerate(zip(words, spaces, strict=True)):
        offsets[index, index + len(word)] = i
        segments.extend([word, gap])
        index += len(word) + len(gap)
    result = [Analysis() for _ in words]
    for a, b, item in morphemes("".join(segments)):
        i = offsets.get((a, b))
        if i is None or item.part_of_speech()[0] not in POS:
            continue
        reading = item.reading_form() if not item.is_oov() else ""
        result[i] = Analysis(
            (POS[item.part_of_speech()[0]], item.dictionary_form()), reading
        )
    return result
