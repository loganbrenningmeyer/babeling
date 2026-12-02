"""Fill missing reader word links from recognized verbal expressions."""

import sqlite3
from collections.abc import Iterator
from collections.abc import Set as AbstractSet
from contextlib import closing
from functools import lru_cache
from pathlib import Path
from typing import Protocol

import spacy
from spacy.language import Language
from spacy.tokens import Doc

CONTENT_POS = {"ADJ", "ADV", "NOUN", "NUM", "PROPN", "VERB"}
MAX_PHRASE_TOKENS = 10


class TokenBlock(Protocol):
    words: list[str]
    spaces: list[str]
    sent_ids: list[int]
    sent_to_word_ids: dict[int, list[int]]


@lru_cache(maxsize=8)
def verb_phrases(dictionary: Path, lang: str) -> frozenset[str]:
    """Read just the headwords from the installed Wiktionary artifact, once per process."""
    uri = dictionary.resolve().as_uri() + "?mode=ro&immutable=1"
    with closing(sqlite3.connect(uri, uri=True)) as db:
        rows = db.execute(
            "SELECT lemma FROM dict_entries WHERE lang=? AND pos='verb' AND instr(lemma, ' ') > 0",
            (lang,),
        )
        return frozenset(lemma.lower().replace("’", "'") for (lemma,) in rows)


@lru_cache(maxsize=1)
def english_phrase_parser() -> Language:
    return spacy.load("en_core_web_sm", exclude=["ner"])


def _tag_sentence(
    block: TokenBlock, sentence: int, ids: list[int], nlp: Language
) -> Doc | None:
    # Give spaCy the reader's exact word boundaries, including elided French articles.
    if not (len(block.words) == len(block.spaces) == len(block.sent_ids)):
        return None
    if any(
        i != ids[0] + offset
        or not 0 <= i < len(block.words)
        or block.sent_ids[i] != sentence
        or not block.words[i]
        for offset, i in enumerate(ids)
    ):
        return None
    words = [block.words[i] for i in ids]
    spaces = [bool(block.spaces[i]) for i in ids]
    return nlp(Doc(nlp.vocab, words=words, spaces=spaces))


def _phrase_members(tokens: Doc, headwords: AbstractSet[str]) -> Iterator[list[int]]:
    """Yield content-word positions from leftmost, longest dictionary matches."""
    start = 0
    while start < len(tokens):
        end = start + 1
        members = []
        content = []
        surface = ""
        normalized = ""
        has_verb = False
        for j in range(start, min(start + MAX_PHRASE_TOKENS, len(tokens))):
            word = tokens[j]
            if word.is_punct:
                break
            is_verb = word.pos_ in {"AUX", "VERB"}
            separator = tokens[j - 1].whitespace_ if j > start else ""
            surface += separator + word.lower_.replace("’", "'")
            # Match the first verb by lemma, preserving fixed words
            # elsewhere in the entry (including participles of other verbs).
            form = word.lemma_.lower() if is_verb and not has_verb else word.lower_
            has_verb = has_verb or is_verb
            normalized += separator + form.replace("’", "'")
            if (is_verb or word.pos_ in CONTENT_POS) and not word.text.endswith(("'", "’")):
                content.append(j)
            if has_verb and len(content) >= 2 and (
                normalized in headwords or surface in headwords
            ):
                end = j + 1
                members = content.copy()
        if members:
            yield members
        start = end


def fill_phrase_links(
    source: TokenBlock,
    target: TokenBlock,
    forward: dict[int, list[int]],
    inverse: dict[int, list[int]],
    source_nlp: Language,
    target_nlp: Language,
    headwords: AbstractSet[str],
) -> bool:
    """Add only missing links on which the already-aligned members agree."""
    changed = False
    for sentence, src_ids in source.sent_to_word_ids.items():
        tgt_ids = target.sent_to_word_ids.get(sentence)
        if not tgt_ids or all(forward.get(i) for i in src_ids):
            continue
        tagged_source = _tag_sentence(source, sentence, src_ids, source_nlp)
        if tagged_source is None:
            continue
        target_pos = None
        for positions in _phrase_members(tagged_source, headwords):
            members = [src_ids[p] for p in positions]
            missing = [i for i in members if not forward.get(i)]
            # The phrase can share a highlight when its aligned words agree on the target.
            seeds = {frozenset(forward[i]) for i in members if forward.get(i)}
            if not missing or len(seeds) != 1:
                continue
            targets = seeds.pop()
            if target_pos is None:
                tagged = _tag_sentence(target, sentence, tgt_ids, target_nlp)
                if tagged is None:
                    break
                target_pos = {i: token.pos_ for i, token in zip(tgt_ids, tagged)}
            if not targets.issubset(target_pos) or not any(
                target_pos[j] in CONTENT_POS for j in targets
            ):
                continue
            for i in missing:
                forward[i] = sorted(targets)
            for j in targets:
                inverse[j] = sorted(set(inverse.get(j, ())).union(missing))
            changed = True
    return changed


def reader_phrase_words(target, language, nlp, headwords, candidate_ids):
    """Find dictionary phrase members on the reader's existing target indices."""
    found = set()
    for sentence, ids in target.sent_to_word_ids.items():
        if candidate_ids.isdisjoint(ids):
            continue
        doc = _tag_sentence(target, sentence, ids, nlp)
        if doc is None:
            continue
        if language != "en":
            for group in _phrase_members(doc, headwords):
                found.update(ids[i] for i in group)
            continue
        # English verb particles can be separated from their verb by an object.
        for particle in doc:
            verb = particle.head
            if verb.pos_ != "VERB" or particle.dep_ not in {"prt", "advmod"}:
                continue
            if particle.dep_ == "advmod" and not any(
                child.dep_ == "dobj" and verb.i < child.i < particle.i
                for child in verb.children
            ):
                continue
            if f"{verb.lemma_.lower()} {particle.lower_}" in headwords:
                found.update((ids[verb.i], ids[particle.i]))
    return found
