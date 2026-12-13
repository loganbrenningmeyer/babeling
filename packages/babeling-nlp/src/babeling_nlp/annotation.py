"""Shared annotation input and reader card formatting."""

import hashlib
import json
from textwrap import dedent

from babeling_nlp.define import (
    is_valid_ipa,
    prompt_candidates,
)


def annotation_input(candidates, src_marked_sent, tgt_marked_sent):
    return dedent(
        f"""
        [Source sentence]
        {src_marked_sent}

        [Target sentence]
        {tgt_marked_sent}

        [Dictionary candidates (JSON)]
        {json.dumps(prompt_candidates(candidates), ensure_ascii=False)}

        Select a candidate only if it fits and return ONLY valid JSON following the system instructions.
    """
    ).strip()


def selected_ipa(data, candidates, lang):
    """Only trust a sense actually sent for this lookup and matching the returned headword."""
    lemma, pos = data["lemma"], data["pos_lemma"]
    records = [c for c in candidates if c["lemma"] == lemma and c["pos"] == pos]
    selected = [
        c
        for c in records
        if any(sense["id"] == data.get("sense_id") for sense in c["senses"])
    ]
    if len(selected) != 1:
        return None, None
    entry = selected[0]
    ipa = entry["ipa"] if is_valid_ipa(entry["ipa"]) else None
    variants = {c["ipa"].replace(".", "") for c in records if is_valid_ipa(c["ipa"])}
    # A translated edition can attach the first pronunciation to every sense.
    # With competing readings, prefer the contextual IPA over that evidence.
    if len(variants) > 1 and entry["gloss_lang"] != lang:
        ipa = None
    form = None
    if data["pos_form"] == pos:
        if entry["direct"]:
            # Written forms like present and past "read" can be identical.
            if data["ipa_lemma"] == data["ipa_form"]:
                form = ipa
        elif is_valid_ipa(entry["form_ipa"]) and len(variants) == 1:
            # Form rows have no source ID. One row for "leads" covers both vowels.
            form = entry["form_ipa"]
    return ipa, form


def sense_key(data, candidates, lang):
    """Qualify an edition/source/ordinal by its actual content across rebuilds."""
    matches = [
        sense for entry in candidates
        if entry["lemma"] == data.get("lemma") and entry["pos"] == data.get("pos_lemma")
        for sense in entry.get("senses", []) if sense["id"] == data.get("sense_id")
    ]
    if len(matches) != 1:
        return None
    return dictionary_sense_key(lang, data["lemma"], data["pos_lemma"], matches[0])


def dictionary_sense_key(lang, lemma, pos, sense):
    raw = json.dumps([lang, lemma, pos, sense], sort_keys=True)
    return f"v3:{sense['id']}:{hashlib.sha256(raw.encode()).hexdigest()}"


def reader_card(data, tgt_word, tgt_lang, candidates=()):
    ipa_lemma, ipa_form = selected_ipa(data, candidates, tgt_lang)

    # Prefer dictionary pronunciations when available.
    ipa_lemma = data["ipa_lemma"] if ipa_lemma is None else f"/{ipa_lemma}/"
    ipa_form = data["ipa_form"] if ipa_form is None else f"/{ipa_form}/"

    return {
        "learning_form": data.get("learning_form", ""),
        "definition": {
            "form": tgt_word,
            "sense_key": sense_key(data, candidates, tgt_lang),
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
