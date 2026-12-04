"""Shared annotation input and reader card formatting."""
import json
from textwrap import dedent

from babeling_nlp.define import get_lemma_ipa, get_form_ipa


def annotation_input(candidates, src_marked_sent, tgt_marked_sent):
    return dedent(
        f"""
        [Source sentence]
        {src_marked_sent}

        [Target sentence]
        {tgt_marked_sent}

        [Dictionary candidates (JSON)]
        {json.dumps(candidates, ensure_ascii=False)}

        Select the best candidate and return ONLY valid JSON following the system instructions.
    """
    ).strip()


def reader_card(data, tgt_word, tgt_lang):
    ipa_lemma = get_lemma_ipa(data["lemma"], data["pos_lemma"], tgt_lang)
    ipa_form = get_form_ipa(tgt_word, tgt_lang, data["lemma"], data["pos_form"])

    # Prefer dictionary pronunciations when available.
    ipa_lemma = data["ipa_lemma"] if ipa_lemma is None else f"/{ipa_lemma}/"
    ipa_form = data["ipa_form"] if ipa_form is None else f"/{ipa_form}/"

    return {
        "definition": {
            "form": tgt_word,
            "pos_form": data.get("pos_form"),
            "ipa_form": ipa_form,
            "lemma": data.get("lemma"),
            "pos_lemma": data.get("pos_lemma"),
            "ipa_lemma": ipa_lemma,
            "gloss": data.get("gloss"),
        },
        "usage": {
            "explanation": data.get("explanation"),
            "examples": data.get("examples"),
        },
    }
