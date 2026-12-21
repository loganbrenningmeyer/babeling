"""Separate French reporting clauses only in the copy sent for translation."""

import re

from .schemas.translate import (
    InputParagraph,
    TranslationRequestPayload,
    TranslationResponsePayload,
)

TARGETS = frozenset({"en", "de", "it"})

# Limit the recognizer to one complete guillemet span and a short, inverted
# reporting clause. A generic noun phrase here also matches ordinary speech.
_VERB = (
    r"(?:dit|disait|répondit|répliqua|demanda|murmura|reprit|rétorqua|souffla|"
    r"soupira|s[’']écria|s[’']exclama|cria|hurla|chuchota|lança|précisa|"
    r"ordonna|assura|avoua|conclut|ajouta|s[’']étonna|insista|répéta|expliqua|"
    r"annonça|suggéra|conseilla|remarqua|grommela|indiqua|intervint|continua|"
    r"corrigea|fit|confirma|protesta|observa|prévint|déclara|affirma|reconnut|"
    r"se dit|se disait|se demanda|pensa|pensait)"
)
_ROLE = (
    r"(?:père|mère|sœur|frère|fils|fille|fillette|enfant|homme|femme|dame|"
    r"roi|reine|prince|princesse|médecin|docteur|professeur|juge|garde|"
    r"marin|capitaine|pilote|guide|voisin|voisine|vieillard|cocher|major|"
    r"comte|comtesse|marquis|vicomte|baron|duc|mousquetaire|soldat|portier)"
)
_SUBJECT = (
    rf"(?:-(?:t-)?(?:il|elle|on|ils|elles)| [A-ZÀ-ÖØ-Þ][a-zà-öø-ÿœ-]+|"
    rf" (?:le |la |son |sa |un |une |l[’'])(?:(?:jeune|petite|vieille|vieil) )?{_ROLE})"
)
_TAG = re.compile(
    rf"(?P<stop>[,!?…])\s+(?:(?:lui|leur|me|nous) )?{_VERB}{_SUBJECT}"
    r"(?P<sep>[.,])\s+(?P<resume>\w)"
)


def _separate(paragraph: InputParagraph) -> InputParagraph:
    sentences = paragraph.sentences
    text = " ".join(s.source for s in sentences)
    if not text.startswith("«") or not text.endswith("»"):
        return paragraph
    if len(text) > 2000 or "--" in text or any(c in text[1:-1] for c in '«»“”"—–'):
        return paragraph
    tags = list(_TAG.finditer(text))
    if len(tags) != 1:
        return paragraph
    tag = tags[0]
    if tag["sep"] == "." and not tag["resume"].isupper():
        return paragraph
    if not any(c.isalpha() for c in text[: tag.start()]):
        return paragraph

    # Insert at existing offsets, never redistribute text across sentence keys.
    # A comma belongs after the close quote. Keep ? and ! inside the speech.
    close = tag.start() if tag["stop"] == "," else tag.end("stop")
    resume = tag.start("resume")
    cursor = 0
    updated = []
    for sentence in sentences:
        value = sentence.source
        end = cursor + len(value)
        # Insert from right to left if both edits fall within this slot.
        if cursor <= resume < end:
            i = resume - cursor
            value = value[:i] + "«" + value[i:]
        if cursor < close <= end:
            i = close - cursor
            value = value[:i] + "»" + value[i:]
        updated.append(sentence.model_copy(update={"source": value}))
        cursor = end + 1
    return paragraph.model_copy(update={"sentences": updated})


def translation_copy(
    request: TranslationRequestPayload, source: str, target: str
) -> TranslationRequestPayload:
    if source != "fr" or target not in TARGETS:
        return request
    paragraphs = [_separate(p) for p in request.paragraphs]
    if all(a is b for a, b in zip(paragraphs, request.paragraphs)):
        return request
    return request.model_copy(update={"paragraphs": paragraphs})


def quotation_issue(
    original: TranslationRequestPayload,
    prepared: TranslationRequestPayload,
    response: TranslationResponsePayload,
) -> str | None:
    """Check only the complete spans we changed, after validating sentence IDs."""
    if original is prepared:
        return None
    for before, after, result in zip(
        original.paragraphs, prepared.paragraphs, response.paragraphs, strict=True
    ):
        if before is after:
            continue
        text = " ".join(s.target for s in result.sentences)
        # German also uses »…« and „…“. Do not count apostrophes as quotes.
        # A straight double quote may denote inches inside typographic speech.
        styles = ("«»", "„“”") if any(ch in text for ch in "«»„“”") else ('"',)
        for marks in styles:
            sequence = "".join(ch for ch in text if ch in marks)
            if not sequence:
                continue
            # The orientation of German guillemets differs from Italian.
            pairs = {"«»", "»«", "„“", "“”", '""'}
            if any(
                sequence[i : i + 2] not in pairs for i in range(0, len(sequence), 2)
            ):
                return f"Balance the dialogue quotation marks in paragraph p{before.par_id + 1}. Keep narration outside the spoken text."
    return None
