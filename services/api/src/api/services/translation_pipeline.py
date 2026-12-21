import logging
import re
from collections import Counter
from itertools import pairwise
from unicodedata import normalize

from api import config
from babeling_nlp.french_dialogue import quotation_issue, translation_copy
from babeling_nlp.luna_translation import InvalidTranslationPayload, translate_segmented
from binaryalign.tokenization import Segmenter
from api.services.segmenter import get_segmenter
from api.services.gemini import load_prompt
from babeling_nlp.schemas.translate import (
    InputSentence,
    InputParagraph,
    TranslationRequestPayload,
    TranslationResponsePayload,
)
from api.schemas.translate import (
    TranslateSentence,
    TranslateParagraph,
    TranslateResponse,
)
from api.utils import strip_control_chars


logger = logging.getLogger(__name__)
_QUOTE_MARKS = "\"'’‘“”„«»‹›—–"
_SENTENCE_END = ".!?…؟۔"
_TERMINAL_PUNCTUATION = tuple(_SENTENCE_END)


class TranslationFailedError(Exception):
    """Both attempts produced a translation the reader cannot use."""


def build_target_text(response: TranslationResponsePayload, language=None) -> str:
    paragraphs: list[str] = []

    for par in response.paragraphs:
        sent_texts = [
            sent.target.strip()
            for sent in par.sentences
            if sent.target.strip()
        ]

        if sent_texts:
            paragraphs.append(("" if language == "ja" else " ").join(sent_texts))

    return "\n\n".join(paragraphs)


def build_translate_paragraphs(
    request: TranslationRequestPayload,
    response: TranslationResponsePayload,
) -> list[TranslateParagraph]:
    """Pair validated target sentences with the original source text and IDs."""
    paragraphs: list[TranslateParagraph] = []

    for src_par, tgt_par in zip(request.paragraphs, response.paragraphs):
        sentences: list[TranslateSentence] = []

        for src_sent, tgt_sent in zip(src_par.sentences, tgt_par.sentences):
            sentences.append(
                TranslateSentence(
                    sent_id=src_sent.sent_id,
                    source=src_sent.source,
                    target=tgt_sent.target,
                )
            )

        paragraphs.append(
            TranslateParagraph(
                par_id=src_par.par_id,
                sentences=sentences,
            )
        )

    return paragraphs


def alignment_issue(
    request: TranslationRequestPayload, response: TranslationResponsePayload
) -> str | None:
    src_par_ids = [par.par_id for par in request.paragraphs]
    tgt_par_ids = [par.par_id for par in response.paragraphs]
    if src_par_ids != tgt_par_ids:
        return f"Expected paragraph IDs {src_par_ids}, received {tgt_par_ids}."

    for src_par, tgt_par in zip(request.paragraphs, response.paragraphs):
        src_ids = [sent.sent_id for sent in src_par.sentences]
        tgt_ids = [sent.sent_id for sent in tgt_par.sentences]
        if src_ids != tgt_ids:
            return f"Paragraph {src_par.par_id} expected sentence IDs {src_ids}, received {tgt_ids}."
        for src, tgt in zip(src_par.sentences, tgt_par.sentences):
            if src.source.strip() and not tgt.target.strip():
                return f"Paragraph {src_par.par_id}, sentence {src.sent_id} needs a nonblank translation."
    return None


def _normalize_sentence(text: str) -> str:
    text = normalize("NFC", text).replace("’", "'")
    return " ".join(text.split()).strip(f" {_QUOTE_MARKS}{_SENTENCE_END}¿¡").lower()


def _fallback_sentences(text):
    if re.search(r"[ぁ-ヿ]", text):
        return get_segmenter("ja").split_sents_punct(text)
    if re.search(r"[가-힣]", text):
        return get_segmenter("ko").split_sents_punct(text)
    if re.search(r"[\u0600-\u06ff]", text):
        return get_segmenter("ar").split_sents_punct(text)
    return Segmenter.split_sents_punct(text)


def adjacent_duplicate_pair(
    request: TranslationRequestPayload, response: TranslationResponsePayload
) -> tuple[int, int, int] | None:
    for src_par, tgt_par in zip(request.paragraphs, response.paragraphs):
        for i, (previous, current) in enumerate(pairwise(tgt_par.sentences)):
            current_text = _normalize_sentence(current.target)
            # Distinct source interjections can have the same one-word translation.
            if len(current_text.split()) < 2:
                continue
            parts = _fallback_sentences(previous.target)
            if len(parts) < 2 or not any(_normalize_sentence(part) for part in parts[:-1]):
                continue
            trailing = parts[-1]
            if not trailing.rstrip(f" {_QUOTE_MARKS}").endswith(_TERMINAL_PUNCTUATION):
                continue
            if _normalize_sentence(trailing) != current_text:
                continue

            previous_source = src_par.sentences[i].source
            current_source = _normalize_sentence(src_par.sentences[i + 1].source)
            # Preserve deliberate repetition, including an earlier quoted occurrence.
            # Dialogue tags and ellipses can hide a repeated source clause
            # from the splitter. Require a punctuation boundary before it.
            # A vocative can contain its own comma ("Oh, Mr. Cuthbert!").
            # Match the entire tail, still requiring a real clause boundary.
            normalized = _normalize_sentence(previous_source)
            if (len(current_source.split()) >= 2 and normalized.endswith(current_source)
                    and normalized[:-len(current_source)].rstrip().endswith(tuple(",;:!?—–…،؛؟"))):
                continue
            if current_source == _normalize_sentence(previous_source) or any(
                current_source == _normalize_sentence(part)
                for part in _fallback_sentences(previous_source)
            ):
                continue
            return src_par.par_id, previous.sent_id, current.sent_id
    return None


def _adjacent_duplicate_issue(
    request: TranslationRequestPayload, response: TranslationResponsePayload
) -> str | None:
    pair = adjacent_duplicate_pair(request, response)
    if pair is None:
        return None
    pid, previous, current = pair
    return (f"In paragraph {pid+1}, translation {previous+1} ends with "
            f"the full text of translation {current+1}. Translate each source sentence "
            "only in its own entry and review the dialogue punctuation across both entries.")


_CITATION = re.compile(r"\[\s*\d+(?:\s*[,;،؛–—-]\s*\d+)*\s*\]")


def _citation_sentences(text, segmenter):
    pieces = segmenter.split_sents(text)
    if "[" not in text or len(pieces) < 2:
        return pieces
    protected = set()
    for match in _CITATION.finditer(text):
        # Keep numeric references with the clause they qualify. A reference
        # after a finished sentence may instead begin the next sentence.
        start, end = match.span()
        before = text[:start].rstrip()
        if before.endswith((".", "!", "?", "؟", "۔")) and not before.lower().endswith("et al."):
            start += 1
        protected.update(range(start, end))
        if end < len(text) and text[end] in ".,;:،؛":
            protected.add(end)

    merged = []
    cursor = 0
    for piece in pieces:
        start = text.find(piece, cursor)
        if start < 0:
            return pieces
        if merged and start in protected:
            merged[-1] += text[cursor:start] + piece
        else:
            merged.append(piece)
        cursor = start + len(piece)
    return merged


def _citation_spill(request, response):
    def citations(text):
        return Counter(re.sub(r"\s+", "", m.group()) for m in _CITATION.finditer(text))

    for src, tgt in zip(request.paragraphs, response.paragraphs):
        if not any("[" in s.source for s in src.sentences):
            continue
        original = [citations(s.source) for s in src.sentences]
        inventory = set().union(*original)
        for allowed, sentence in zip(original, tgt.sentences):
            extra = (citations(sentence.target) - allowed).keys() & inventory
            if extra:
                return (f"Paragraph {src.par_id + 1}, sentence {sentence.sent_id + 1} has "
                        f"an extra citation {sorted(extra)[0]}. Translate only that sentence's "
                        "source text and keep each reference with its original sentence.")
    return None


def build_translation_request(source_text: str, src_lang: str) -> TranslationRequestPayload:
    # -------------------------
    # Load Segmenter / split into paragraphs & sentences
    # -------------------------
    segmenter = get_segmenter(src_lang)

    # -- Split text -> paragraphs
    src_pars = segmenter.split_pars(source_text)

    # -- Split paragraphs -> sentences
    par_sents = []
    for par in src_pars:
        sents = _citation_sentences(par, segmenter)
        par_sents.append(sents)

    return TranslationRequestPayload(
        paragraphs=[
            InputParagraph(
                par_id=par_id,
                sentences=[
                    InputSentence(
                        sent_id=sent_id,
                        source=sent,
                    )
                    for sent_id, sent in enumerate(par)
                ],
            )
            for par_id, par in enumerate(par_sents)
        ]
    )


def _direction_issue(response, src_lang, tgt_lang):
    """Catch Japanese prose in a Latin-script translation, allowing names and short quotes."""
    if src_lang != "ja" or tgt_lang not in {"en", "fr", "de", "it", "es", "pt"}:
        return None
    for paragraph in response.paragraphs:
        for sentence in paragraph.sentences:
            text = sentence.target
            japanese = len(re.findall(r"[ぁ-ゖァ-ヺ一-鿿]", text))
            if (japanese >= 12 and japanese * 2 > sum(c.isalpha() for c in text)
                    and re.search(r"[ぁ-ゖ]", text)):
                language = config.LANGS[tgt_lang]
                return (f"Japanese prose appeared in the {language} output. "
                        f"Copy existing {language} exactly and translate Japanese into {language}.")
    return None


def run_translation_pipeline(source_text: str, src_lang: str, tgt_lang: str) -> TranslateResponse:
    # -------------------------
    # Build TranslationRequestPayload
    # -------------------------
    sanitized_source_text = strip_control_chars(source_text) or ""
    request = build_translation_request(sanitized_source_text, src_lang)

    # -------------------------
    # Translate with keyed Luna output
    # -------------------------
    prompt = load_prompt("translate_keyed.txt", src_lang, tgt_lang)
    prepared = (
        translation_copy(request, src_lang, tgt_lang)
        if config.FRENCH_DIALOGUE else request
    )
    model_input = prepared
    issue = None
    for attempt in (1, 2):
        quote_error = None
        try:
            instructions = prompt if issue is None else f"{prompt}\nReturn the complete corrected translation. {issue}"
            response = translate_segmented(model_input, instructions)
            issue = (alignment_issue(request, response)
                     or _direction_issue(response, src_lang, tgt_lang)
                     or _adjacent_duplicate_issue(request, response)
                     or _citation_spill(request, response))
            if issue is None:
                quote_error = quotation_issue(request, prepared, response)
                issue = quote_error
        except InvalidTranslationPayload as exc:
            issue = str(exc)
        if issue is None:
            break
        # Keep the speech boundaries for a quote correction only.
        model_input = prepared if quote_error else request
        logger.warning("Invalid Luna translation on attempt %d: %s", attempt, issue)
    else:
        raise TranslationFailedError(
            "Luna could not return a complete translation for this page. Please retry."
        )

    # -------------------------
    # Build translation response information
    # -------------------------
    if "BBLMATH" in sanitized_source_text:
        for original, translated in zip(request.paragraphs, response.paragraphs):
            for source, target in zip(original.sentences, translated.sentences):
                if sorted(re.findall(r"BBLMATH\d+X", source.source)) != sorted(re.findall(r"BBLMATH\d+X", target.target)):
                    target.target = source.source
    target_text = build_target_text(response, tgt_lang)
    paragraphs = build_translate_paragraphs(request, response)

    if src_lang in config.PERSONAL_ONLY:
        # Preserve missing and repeated separators inside each normalized paragraph.
        for text, par in zip(get_segmenter(src_lang).split_pars(sanitized_source_text), paragraphs, strict=True):
            cursor = 0
            for previous, current in pairwise(par.sentences):
                cursor += len(previous.source)
                start = text.index(current.source, cursor)
                previous.source_gap = text[cursor:start]
                cursor = start

    return TranslateResponse(
        source_text=sanitized_source_text,
        target_text=target_text,
        paragraphs=paragraphs,
    )
