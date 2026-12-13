import logging
from functools import lru_cache

from openai import BadRequestError

from api.config import PROMPTS_DIR
from api.services.gemini import annotation_prompt, get_gemini
from babeling_nlp import luna_annotation


@lru_cache(maxsize=128)
def _instructions(src, tgt, src_key, tgt_key, dictionary_first=False):
    prompt = annotation_prompt(src, tgt, dictionary_first)
    for role, key in (("source", src_key), ("target", tgt_key)):
        prompt = prompt.replace(f'"{role}"', f'"{key}"').replace(f"`{role}`", f"`{key}`")
    suffix = (PROMPTS_DIR / "annotate_luna_suffix.txt").read_text(encoding="utf-8")
    return prompt + "\n" + suffix.strip().format(src=src, tgt=tgt, src_key=src_key, tgt_key=tgt_key)


def generate_card(src_lang, tgt_lang, **kwargs):
    return next(card_events(src_lang, tgt_lang, streaming=False, **kwargs))


def card_events(src_lang, tgt_lang, *, streaming=True, dictionary_first=False, **kwargs):
    src_key, tgt_key = (src_lang, tgt_lang) if src_lang != tgt_lang else ("source", "target")
    try:
        args = dict(
            instructions=_instructions(src_lang, tgt_lang, src_key, tgt_key, dictionary_first),
            src_key=src_key, tgt_key=tgt_key, tgt_lang=tgt_lang, **kwargs,
        )
        if streaming:
            yield from luna_annotation.stream_annotation(**args)
        else:
            yield luna_annotation.annotate(**args)
        return
    except luna_annotation.InvalidCard:
        pass
    except BadRequestError as exc:
        if exc.code != "invalid_response":
            raise
        logging.getLogger(__name__).warning(
            "Luna annotation invalid_response (request_id=%s), falling back to Gemini", exc.request_id
        )
    fallback = get_gemini(src_lang, tgt_lang, dictionary_first=True) if dictionary_first else get_gemini(src_lang, tgt_lang)
    yield fallback.annotate(tgt_lang=tgt_lang, **kwargs)
