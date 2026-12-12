import logging
from functools import lru_cache

from openai import BadRequestError

from api.config import PROMPTS_DIR
from api.services.gemini import get_gemini, load_prompt
from babeling_nlp import luna_annotation


@lru_cache(maxsize=128)
def _instructions(src, tgt, src_key, tgt_key):
    prompt = load_prompt("annotate.txt", src, tgt)
    for role, key in (("source", src_key), ("target", tgt_key)):
        prompt = prompt.replace(f'"{role}"', f'"{key}"').replace(f"`{role}`", f"`{key}`")
    suffix = (PROMPTS_DIR / "annotate_luna_suffix.txt").read_text(encoding="utf-8")
    return prompt + "\n" + suffix.strip().format(src=src, tgt=tgt, src_key=src_key, tgt_key=tgt_key)


def generate_card(src_lang, tgt_lang, **kwargs):
    src_key, tgt_key = (src_lang, tgt_lang) if src_lang != tgt_lang else ("source", "target")
    try:
        return luna_annotation.annotate(
            instructions=_instructions(src_lang, tgt_lang, src_key, tgt_key),
            src_key=src_key, tgt_key=tgt_key, tgt_lang=tgt_lang, **kwargs,
        )
    except luna_annotation.InvalidCard:
        pass
    except BadRequestError as exc:
        if exc.code != "invalid_response":
            raise
        logging.getLogger(__name__).warning(
            "Luna annotation invalid_response (request_id=%s), falling back to Gemini", exc.request_id
        )
    return get_gemini(src_lang, tgt_lang).annotate(tgt_lang=tgt_lang, **kwargs)
