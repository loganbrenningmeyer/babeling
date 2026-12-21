from api.config import LANGS, PROMPTS_DIR
from babeling_nlp.gemini_api import GeminiAPI


_gemini: dict[tuple[str, str, bool], GeminiAPI] = {}


def load_prompt(filename: str, src_lang: str, tgt_lang: str) -> str:
    """
    Reads Gemini prompt .txt file and substitutes source / target languages for their tags
    """
    prompt = (PROMPTS_DIR / filename).read_text(encoding="utf-8")
    prompt = prompt.replace("<src_lang>", LANGS[src_lang])
    prompt = prompt.replace("<tgt_lang>", LANGS[tgt_lang])
    if "ar" in (src_lang, tgt_lang):
        prompt += "\nUse natural Modern Standard Arabic for Arabic output. Preserve names, numbers and citations. Do not add full vocalization."
        if filename == "annotate.txt":
            prompt += " Explain attached Arabic particles and pronouns in context when relevant. No dictionary entries are supplied for this pair."
    return prompt


def annotation_prompt(src_lang: str, tgt_lang: str, dictionary_first: bool) -> str:
    prompt = load_prompt("annotate.txt", src_lang, tgt_lang)
    if dictionary_first:
        prompt += "\n" + load_prompt("annotate_dictionary_first.txt", src_lang, tgt_lang)
    return prompt


def get_gemini(src_lang: str, tgt_lang: str, *, dictionary_first: bool = False) -> GeminiAPI:
    """Reuse the client for this reference and reading language pair."""
    key = (src_lang, tgt_lang, dictionary_first)
    if key not in _gemini:
        system_translate = load_prompt("translate_segmented.txt", src_lang, tgt_lang)
        system_explain = annotation_prompt(src_lang, tgt_lang, dictionary_first)
        _gemini[key] = GeminiAPI(system_translate, system_explain)
    return _gemini[key]
