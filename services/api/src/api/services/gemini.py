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
            prompt += " Explain attached Arabic particles and pronouns in context when relevant."
    if "ko" in (src_lang, tgt_lang):
        prompt += "\nPreserve Korean names, dialogue register and honorifics. Use natural spacing in Korean output."
        if filename == "annotate.txt":
            prompt += " Explain Korean particles, verb endings and the dictionary form when relevant."
    if "ja" in (src_lang, tgt_lang):
        prompt += "\nPreserve Japanese register, speaker roles, honorifics and names."
        if tgt_lang == "ja" and filename.startswith("translate"):
            prompt += " Use natural Japanese punctuation without artificial spaces."
        if filename == "annotate.txt":
            prompt += " Explain particles and conjugations in context and give the dictionary form when relevant."
    if "pt" in (src_lang, tgt_lang):
        prompt += "\nUse natural Brazilian Portuguese for generated Portuguese. Preserve the spelling of quoted source text, including European Portuguese."
        if filename == "annotate.txt":
            prompt += " Explain Portuguese contractions and attached pronouns when relevant, with the dictionary form."
    if filename == "translate_keyed.txt":
        prompt += (
            f"\nThe output language is always {LANGS[tgt_lang]}, even on mixed-language pages. "
            f"Copy entries already in {LANGS[tgt_lang]} verbatim, including front matter and headings. "
            f"Translate the remaining text into {LANGS[tgt_lang]}. Never reverse direction."
        )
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
