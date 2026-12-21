import json
import os
import re
import sqlite3
from contextlib import closing
from pathlib import Path
from sqlite3 import Cursor

DB_PATH = Path(os.environ.get("DEFINITIONS_DB_PATH", "/mnt/data/definitions.sqlite"))


# French inversion and imperative forms can have a separate "-vous" token.
# Preserve compounds, genuine suffix entries and the original sentence tokens.
_FRENCH_CLITICS = frozenset(
    "je tu il elle on nous vous ils elles ce le la les lui leur moi toi en y".split()
)


def reader_word(word: str, lang: str) -> str:
    if lang == "fr" and word.startswith("-") and word[1:].casefold() in _FRENCH_CLITICS:
        return word[1:]
    return word


def get_lemmas(word: str, lang: str, cur: Cursor) -> list[str]:
    """
    Return the original word first / append any distinct lemmas from dict_forms.
    """
    cur.execute("SELECT lemma FROM dict_forms WHERE lang=? AND form=?", (lang, word))
    lemmas = [row[0] for row in cur.fetchall()]

    out = []
    for x in [word, *lemmas]:
        if x not in out:
            out.append(x)

    return out


def get_definition_candidates(
    word: str, lang: str, *, max_senses: int | None = 10
) -> list[dict]:
    with closing(
        sqlite3.connect(DB_PATH.resolve().as_uri() + "?mode=ro", uri=True)
    ) as db:
        return lookup_candidates(db.cursor(), word, lang, max_senses)


def selection_candidates(form: str, words: list[str], lang: str) -> list[dict]:
    """Prefer whole expressions, retaining lexical candidates for inflected groups."""
    with closing(sqlite3.connect(DB_PATH.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        cur = db.cursor()
        entries = lookup_candidates(cur, form, lang, 10)
        # Bound prompt size on long alignment groups. Keep distinct homograph records.
        components = list(dict.fromkeys(w for w in words if any(c.isalpha() for c in w)))
        for word in components[:8]:
            for entry in lookup_candidates(cur, word, lang, 10):
                # A component's surface IPA does not describe the whole selection.
                component = {**entry, "direct": False, "form_ipa": None}
                if component not in entries and entry not in entries:
                    entries.append(component)
        return entries


def lookup_candidates(
    cur: Cursor, word: str, lang: str, max_senses: int | None = None, *, reference: str | None = None
) -> list[dict]:
    key = word.lower()
    if cur.execute("PRAGMA user_version").fetchone()[0] != 3:
        raise ValueError("Expected a V3 dictionary (SQLite user_version=3)")
    lemmas = get_lemmas(key, lang, cur)

    links = {
        (lemma, pos): ipa
        for lemma, pos, ipa in cur.execute(
            "SELECT lemma,pos,ipa FROM dict_form_entries WHERE lang=? AND form=?",
            (lang, key),
        )
    }
    rows = cur.execute(
        f"""SELECT lemma,spelling,pos,gloss_lang,source_id,ipa,senses_json
            FROM dict_entries WHERE lang=? AND lemma IN ({",".join("?" for _ in lemmas)})
            AND (gloss_lang = ? OR (? IS NULL AND gloss_lang NOT IN ('ko','ja','pt')))
            ORDER BY lemma,pos,gloss_lang,source_id""",
        [lang, *lemmas, reference, reference],
    ).fetchall()
    matched = {base for base, _, pos, *_ in rows if (base, pos) in links}
    entries = []
    seen = set()
    for base, spelling, pos, edition, source, ipa, raw in rows:
        direct = base == key
        # Participles can be indexed as adjectives under a verb headword.
        participle = base not in matched and pos == "verb" and (base, "adj") in links
        if not direct and (base, pos) not in links and not participle:
            continue
        # Sentence-initial capitals can still denote a common word.
        if word.islower() and spelling != base and lang != "de":
            continue
        senses = []
        for sense in json.loads(raw):
            signature = (
                spelling,
                pos,
                edition,
                ipa,
                sense["gloss"],
                tuple(sense.get("tags", [])),
            )
            if signature in seen:
                continue
            seen.add(signature)
            item = {
                "id": f"{edition}:{source}:{sense['ordinal']}",
                "gloss": sense["gloss"],
            }
            if sense.get("tags"):
                item["tags"] = sense["tags"]
            senses.append(item)
        if senses:
            entries.append(
                {
                    "lemma": spelling,
                    "pos": pos,
                    "gloss_lang": edition,
                    "senses": senses[:max_senses],
                    "ipa": ipa,
                    "form_ipa": links.get((base, pos)),
                    "direct": direct,
                }
            )
    # Native homograph records provide a sense-to-sound mapping that some
    # translated editions lose. Show it to the selector only where it matters.
    variants = {}
    for entry in entries:
        if is_valid_ipa(entry["ipa"]):
            variants.setdefault((entry["lemma"], entry["pos"]), set()).add(
                entry["ipa"].replace(".", "")
            )
    for entry in entries:
        if (
            entry["gloss_lang"] == lang
            and is_valid_ipa(entry["ipa"])
            and len(variants[(entry["lemma"], entry["pos"])]) > 1
        ):
            entry["headword_ipa"] = entry["ipa"]
    entries.sort(key=lambda e: (not e["direct"], e["lemma"] != word))
    return entries


def model_candidates(candidates: list[dict], reference: str) -> list[dict]:
    """Keep source identity and pronunciation together through the model round trip."""
    ordered = sorted(candidates, key=lambda e: e["gloss_lang"] != reference)
    return [{**e, "senses": e["senses"][:10]} for e in ordered]


def prompt_candidates(candidates: list[dict]) -> list[dict]:
    return [
        {k: v for k, v in e.items() if k not in ("ipa", "form_ipa", "direct")}
        for e in candidates
    ]


def dictionary_preview(candidates: list[dict], reference_lang: str) -> dict | None:
    """Return only dictionary fields shared by every possible reading."""

    def agreed(values):
        values = {(value or "").strip() for value in values}
        return values.pop() if len(values) == 1 else ""

    lemma = agreed(entry["lemma"] for entry in candidates)
    pos = agreed(entry["pos"] for entry in candidates)
    # Filtered candidates may omit alternatives. Wait for contextual gloss selection.
    if lemma or pos:
        return {"lemma": lemma, "pos_form": pos, "pos_lemma": pos, "gloss": ""}
    return None


IPA_LETTER_RE = re.compile(r"[a-zæŋœøɐ-ʯ]", re.IGNORECASE)


def is_valid_ipa(ipa: str) -> bool:
    if not ipa:
        return False

    s = ipa.strip()

    # Common placeholder / junk values
    if s in {"...", ".", "-", "–", "—", "_"}:
        return False

    # Must contain at least one IPA letter
    return bool(IPA_LETTER_RE.search(s))
