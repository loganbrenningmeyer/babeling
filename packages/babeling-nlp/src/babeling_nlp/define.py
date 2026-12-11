import os
import json
import re
import sqlite3
from sqlite3 import Cursor
from pathlib import Path
from typing import Any

"""
[Database Format]

[Forms]
dict_forms(
  lang   TEXT,
  form   TEXT,   -- surface form: "accueils", "suis", "reading"
  lemma  TEXT    -- base form: "accueil", "être", "read"
)

('fr', 'accueils', 'accueil')
('fr', 'suis', 'être')
('fr', 'suis', 'suivre')
('en', 'reading', 'read')

[Entries]
dict_entries(
  lang        TEXT,
  lemma       TEXT,
  pos         TEXT,   -- "noun", "verb", etc.
  ipa         TEXT,   -- one canonical IPA
  senses_json TEXT,   -- JSON list of senses
  raw_json    TEXT    -- optional, for debugging
)

PRIMARY KEY (lang, lemma, pos)

senses = [
  {
    "gloss": "Cérémonie ou prestation réservée à un nouvel arrivant...",
    "tags": [],
    "examples": []
  },
  {
    "gloss": "Lieu où sont accueillies les personnes.",
    "tags": []
  }
]
"""

DB_PATH = Path(os.environ.get("DEFINITIONS_DB_PATH", "/mnt/data/definitions.sqlite"))


def get_lemmas(word: str, lang: str, cur: Cursor) -> list[str]:
    """
    Return the original word first / append any distinct lemmas from dict_forms.
    """
    cur.execute(
        "SELECT lemma FROM dict_forms WHERE lang=? AND form=?",
        (lang, word)
    )
    lemmas = [row[0] for row in cur.fetchall()]

    out = []
    for x in [word, *lemmas]:
        if x not in out:
            out.append(x)

    return out


def get_lemma_entries(lemmas: list[str], lang: str, cur: Cursor, max_senses: int | None = 10) -> list[dict]:
    """
    Returns definition info for the possible lemmas / lang for use
    in determining the proper lemma / POS in the context of the text
    """
    cur.execute(
        f"""
        SELECT lemma, pos, senses_json, gloss_lang
        FROM dict_entries
        WHERE lang=? AND lemma IN ({','.join('?' for _ in lemmas)})
        """,
        [lang, *lemmas]
    )
    rows = cur.fetchall()

    entries = []
    for lemma, pos, senses_json, gloss_lang in rows:
        # -------------------------
        # Limit entry glosses to max_senses
        # -------------------------
        senses = json.loads(senses_json)
        glosses = [s["gloss"] for s in senses[:max_senses]]

        entries.append({
            "lemma": lemma,
            "pos": pos,
            "glosses": glosses,
            "gloss_lang": gloss_lang
        })
    
    return entries


def get_definition_candidates(word: str, lang: str, *, max_senses: int | None = 10) -> list[dict]:
    """
    Given a word / lang, gets definition info for all candidate lemmas 
    that map to the word

    Returns:
        candidates (list[dict]): List of definition info for each candidate lemma
            - {"lemma": str, "pos": str, "glosses": list[str], "gloss_lang": str}
    """
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()

    word = word.lower()

    # -------------------------
    # Determine lemma(s)
    # -------------------------
    lemmas = get_lemmas(word, lang, cur)

    # -------------------------
    # Get candidate definition info
    # -------------------------
    candidates = get_lemma_entries(lemmas, lang, cur, max_senses)

    return candidates



def dictionary_preview(candidates: list[dict], reference_lang: str) -> dict | None:
    """Return only dictionary fields shared by every possible reading."""
    def agreed(values):
        values = {(value or "").strip() for value in values}
        return values.pop() if len(values) == 1 else ""

    lemma = agreed(entry["lemma"] for entry in candidates)
    pos = agreed(entry["pos"] for entry in candidates)
    gloss = ""
    if all(entry["gloss_lang"] == reference_lang and entry["glosses"] for entry in candidates):
        gloss = agreed(gloss for entry in candidates for gloss in entry["glosses"])
    if lemma or pos or gloss:
        return {"lemma": lemma, "pos_form": pos, "pos_lemma": pos, "gloss": gloss}
    return None


def get_lemma_ipa(lemma: str, pos: str, lang: str) -> str:
    """Look up pronunciation for the selected lemma / part of speech."""
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()

    cur.execute(
        """
        SELECT ipa
        FROM dict_entries
        WHERE lang=? AND lemma=? AND pos=?
        """,
        (lang, lemma, pos)
    )
    row = cur.fetchone()

    if row and row[0]:
        ipa = row[0]
        return ipa if is_valid_ipa(ipa) else None
    else:
        return None


def get_form_ipa(form: str, lang: str, lemma: str | None = None, pos: str | None = None) -> str | None:
    """
    Return IPA for a surface form if available in dict_form_entries.
    If lemma/pos are provided, the lookup is constrained; otherwise returns
    the first IPA found for the (lang, form).
    """
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()

    form = form.lower()

    if lemma and pos:
        cur.execute(
            """
            SELECT ipa
            FROM dict_form_entries
            WHERE lang=? AND form=? AND lemma=? AND pos=?
            """,
            (lang, form, lemma, pos)
        )
    else:
        cur.execute(
            """
            SELECT ipa
            FROM dict_form_entries
            WHERE lang=? AND form=?
            LIMIT 1
            """,
            (lang, form)
        )

    row = cur.fetchone()

    if row and row[0]:
        ipa = row[0]
        return ipa if is_valid_ipa(ipa) else None
    else:
        return None


IPA_LETTER_RE = re.compile(r"[a-zɑæʃʒŋœøɥɲ]", re.IGNORECASE)
def is_valid_ipa(ipa: str) -> bool:
    if not ipa:
        return False

    s = ipa.strip()

    # Common placeholder / junk values
    if s in {"...", ".", "-", "–", "—", "_"}:
        return False

    # Must contain at least one IPA letter
    return bool(IPA_LETTER_RE.search(s))
