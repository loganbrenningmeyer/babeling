import logging

from babeling_nlp.luna_translation import InvalidTranslationPayload, translate_segmented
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


class TranslationFailedError(Exception):
    """Both attempts produced a translation the reader cannot use."""


def build_target_text(response: TranslationResponsePayload) -> str:
    paragraphs: list[str] = []

    for par in response.paragraphs:
        sent_texts = [
            sent.target.strip()
            for sent in par.sentences
            if sent.target.strip()
        ]

        if sent_texts:
            paragraphs.append(" ".join(sent_texts))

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
        sents = segmenter.split_sents(par)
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
    issue = None
    for attempt in (1, 2):
        try:
            instructions = prompt if issue is None else f"{prompt}\nReturn the complete corrected translation. {issue}"
            response = translate_segmented(request, instructions)
            issue = alignment_issue(request, response)
        except InvalidTranslationPayload as exc:
            issue = str(exc)
        if issue is None:
            break
        logger.warning("Invalid Luna translation on attempt %d: %s", attempt, issue)
    else:
        raise TranslationFailedError(
            "Luna could not return a complete translation for this page. Please retry."
        )

    # -------------------------
    # Build translation response information
    # -------------------------
    target_text = build_target_text(response)
    paragraphs = build_translate_paragraphs(request, response)

    return TranslateResponse(
        source_text=sanitized_source_text,
        target_text=target_text,
        paragraphs=paragraphs,
    )
