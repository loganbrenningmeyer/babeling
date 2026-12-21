"""Offset-preserving Modern Standard Arabic segmentation for the bilingual reader."""

from dataclasses import dataclass

import regex as re
import spacy
from spacy.tokens import Doc

from .segmenter import Segmenter

# Prefer reader-visible words over morphological splits. Protect structured Latin
# runs but do not interpret "انتهى.بدأ" as a domain name. Keep punctuation outside.
_WEB = r"""
    (?:[a-z0-9_][a-z0-9_.+%-]{0,63}@(?:[a-z0-9-]+\.)+[a-z]{2,24}
      |(?:https?://|www\.)[\w.-]*\w
      |(?:[a-z0-9_][a-z0-9_-]{0,62}\.){1,8}(?:com|org|net|edu|gov|io|co|ai|info|me|sa|eg|ae|uk|fr|de|pdf|txt|epub|html?|docx?|jpg|png)\b)
    (?:[/?\#][\p{L}\p{M}\d_.~:/?\#@!$&'*+,;=%-]*[\p{L}\p{M}\d_~/\#%=-]|/)?
"""
_TOKEN = re.compile(
    rf"""
    \s++
    | BBLMATH\d+X
    | (?i:{_WEB})
    | [0-9\#*]\ufe0f?\u20e3
    | [\#@][\p{{L}}\p{{M}}\d_]+
    | (?:[A-Za-z]\.){{2,}} | (?i:Dr|Prof|Mr|Mrs|Ms)\.
    | ق\.[مب](?!\p{{L}}) | أ\.د\. | ر\.س\. | [أد]\.
    | \d{{4}}-\d{{2}}-\d{{2}}(?!\d)
    | \d+(?:[.:٫٬,/]\d+)*
    | [\p{{Arabic}}&&\p{{L}}]*\p{{Latin}}[\p{{Latin}}\p{{M}}\d]*(?:[-‐‑’'][\p{{Latin}}\d][\p{{Latin}}\p{{M}}\d]*)*
    | \p{{L}}[\p{{L}}\p{{M}}\u200c\u200d]*
    | \.{{2,}}
    | \p{{Grapheme_Cluster_Break=Prepend}}+(?=\s)
    | \X
""",
    re.VERBOSE | re.VERSION1,
)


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


def _tokens(text: str) -> Surface:
    return Surface(
        text, tuple(m.span() for m in _TOKEN.finditer(text) if not m[0].isspace())
    )


_END = set(".!?؟۔！？。") | {".."}
_CLOSE = set("»”’›)]}﴾")
_CONTINUE = set("،؛,;:")
_BLANK = re.compile(r"\n[^\S\n]*\n|\u2029")


def _paragraph_break(gap):
    return bool(_BLANK.search(gap.replace("\r\n", "\n").replace("\r", "\n")))


_EMOJI = re.compile(r"\p{Extended_Pictographic}|\p{Regional_Indicator}")
_BIDI = set("\u061c\u200e\u200f\u202c\u2069")


def _line_start(spaces, i):
    return not i or any(c in spaces[i - 1] for c in "\n\r\u2028\u2029")


def _list_item(words, i):
    return words[i] in {"—", "–", "-", "•"} or (
        words[i].isdecimal()
        and len(words[i]) <= 3
        and words[i + 1 : i + 2] in (["."], [")"])
    )


# Transliterated Latin initials in names and news, with or without spaces.
_LETTER_NAMES = frozenset(
    [
        "إيه",
        "اي",
        "أي",
        "آي",
        "بي",
        "بى",
        "سي",
        "سى",
        "دي",
        "دى",
        "إي",
        "اف",
        "أف",
        "إف",
        "جي",
        "اتش",
        "إتش",
        "آيتش",
        "جاي",
        "كي",
        "كاي",
        "ال",
        "إل",
        "ام",
        "إم",
        "ان",
        "إن",
        "أو",
        "او",
        "پي",
        "كيو",
        "آر",
        "ار",
        "اس",
        "إس",
        "تي",
        "يو",
        "في",
        "دبليو",
        "إكس",
        "اكس",
        "واي",
        "زد",
        "زي",
    ]
)


def _protected_period(words, spaces, i):
    if not i:
        return False
    prev = words[i - 1]
    following = words[i + 1] if i + 1 < len(words) else ""
    if _line_start(spaces, i - 1) and _list_item(words, i - 1):
        return True
    if following in _LETTER_NAMES and (
        prev in _LETTER_NAMES or (prev.startswith("و") and prev[1:] in _LETTER_NAMES)
    ):
        return True
    if prev == "ق" and following in {"م", "ب", "م.", "ب."}:
        return True
    if prev in {"ق.م", "ق.ب"} and following in {
        "تقريبا",
        "تقريباً",
        "تقريبًا",
        "حتى",
        "في",
        "على",
        "عندما",
        "إلى",
    }:
        return True
    if prev == "م" and following.isalpha() and (i == 1 or not words[i - 2].isdecimal()):
        return True
    if prev in {"ص", "ج", "ط", "رقم"} and following[:1].isdecimal():
        return True
    # A middle initial between two names. Avoid merging after digits and years.
    if (
        prev in {"ز", "ح", "ع", "س"}
        and i >= 2
        and words[i - 2].isalpha()
        and following.isalpha()
    ):
        return True
    # Spaced personal initials, including the last initial in a sequence.
    if len(prev) == 1 and prev.isalpha() and following.isalpha():
        return (len(following) == 1 and words[i + 2 : i + 3] == ["."]) or (
            i >= 3
            and words[i - 2] == "."
            and len(words[i - 3]) == 1
            and words[i - 3].isalpha()
        )
    return False


def _after_terminal(words, spaces, j):
    """Keep a run of closers, emoji and attached references with its sentence."""
    n = len(words)
    while j < n and not _paragraph_break(spaces[j - 1]):
        t = words[j]
        if _line_start(spaces, j) and t not in _CLOSE:
            break
        if (
            (
                t in _CLOSE
                or t in _END
                or t in _BIDI
                or t in ("…", "...")
                or _EMOJI.match(t)
            )
            or t in ('"', "'")
            and not spaces[j - 1]
        ):
            j += 1
        elif t == "[" and not spaces[j - 1] and j + 2 < n and words[j + 1].isdecimal():
            k = j + 2
            while (
                k + 1 < n
                and words[k] in {"،", ",", "-", "–"}
                and words[k + 1].isdecimal()
            ):
                k += 2
            if k >= n or words[k] != "]":
                break
            j = k + 1
        elif words[j : j + 3] in (["•"] * 3, ["*"] * 3):
            j += 3
        else:
            break
    return j


_QUESTION_STARTS = {
    "هل",
    "متى",
    "ماذا",
    "لماذا",
    "أين",
    "كيف",
    "أليس",
    "أليست",
    "ألم",
    "ألا",
    "فهل",
    "فمتى",
    "فماذا",
    "فلماذا",
    "فأين",
    "فكيف",
    "فما",
    "فمن",
}


def _new_question(words, j):
    # Require the next clause to end in a question. Bound lookahead on
    # unpunctuated text and leave hesitant fragments like "أنا ... أنا هنا" intact.
    if words[j] not in _QUESTION_STARTS:
        return False
    for w in words[j + 1 : j + 41]:
        if w in _END or w in {"…", "...", "،", "؛", ":"}:
            return w in {"؟", "?", "？"}
    return False


def _sentences(surface: Surface) -> Surface:
    words, spaces = surface.arrays()
    start = i = 0
    n = len(words)
    spans = []
    while i < n:
        w = words[i]
        j = i + 1
        end = w in _END
        if (
            w in ("ر.س.", "U.S.", "U.S.A.")
            and j < n
            and words[j] in {"ثم", "وكان", "وقد", "بعدها", "وفي", "لكن", "لكنّ"}
        ):
            end = True
        # Two dots often separate sentences in Arabic news. An ellipsis
        # inside a clause signals a pause unless it closes quoted speech.
        if w == ".":
            if words[j : j + 2] == [".", "."] and not any(
                _line_start(spaces, k) for k in (j, j + 1)
            ):
                j += 2
                end = False
            else:
                end = not _protected_period(words, spaces, i)
        if w in ("…", "..."):
            # A pause in dialogue can also bracket a stage direction.
            end = j < n and (
                words[j] in _CLOSE
                or _new_question(words, j)
                or (
                    words[j] == "("
                    and j + 1 < n
                    and words[j + 1]
                    in {"يدخل", "تدخل", "يخرج", "تخرج", "يضحك", "تضحك", "يبكي", "تبكي"}
                )
                or (i > start and words[i - 1] == ")" and words[start] == "(")
            )
        # Parenthetical asides such as "ذهب (!) إلى" continue the clause.
        if (
            end
            and j < n
            and words[j] == ")"
            and "(" in words[max(start + 1, i - 18) : i]
            and ")" not in words[max(start + 1, i - 18) : i]
        ):
            end = False
        if end:
            j = _after_terminal(words, spaces, j)
            if j < n and words[j] in _CONTINUE:
                end = False
            if (
                j < n
                # Attach a reporting clause only to a standalone utterance.
                # A full introductory clause may already precede the quotation.
                and words[start] in {"«", "“", '"', "—", "–", "-"}
                and words[j - 1] in {"»", "”", '"'}
                and words[j] in {"قال", "قالت", "سأل", "سألت", "أجاب", "أجابت"}
                and not _line_start(spaces, j)
            ):
                end = False
        if j < n and _line_start(spaces, j):
            end = end or _paragraph_break(spaces[j - 1]) or _list_item(words, j)
        if end or j == n:
            spans.append((surface.spans[start][0], surface.spans[j - 1][1]))
            start = j
        i = j
    return Surface(surface.text, tuple(spans))


class _ArabicTokenizer:
    """Keep direct spaCy callers on the same offsets, even with non-ASCII gaps."""

    def __init__(self, vocab):
        self.vocab = vocab

    def __call__(self, text):
        tokens = _tokens(text)
        starts = {i for i, _ in _sentences(tokens).spans}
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


class ArabicSurface(Segmenter):
    """Explicit opt-in. No trained tagger, parser or morphological splitting."""

    def __init__(self):
        self.nlp = spacy.blank("ar")
        self.nlp.tokenizer = _ArabicTokenizer(self.nlp.vocab)

    def token_surface(self, text: str) -> Surface:
        return _tokens(text)

    def sentence_surface(self, text: str) -> Surface:
        return _sentences(_tokens(text))

    def tokenize_with_spaces(self, text: str) -> tuple[list[str], list[str]]:
        # Legacy arrays encode trailing gaps only. For indentation use token_surface.
        return self.token_surface(text).arrays()

    @staticmethod
    def split_sents_punct(text: str) -> list[str]:
        return _sentences(_tokens(text)).arrays()[0]

    def split_sents(self, text: str) -> list[str]:
        return self.split_sents_punct(text)
