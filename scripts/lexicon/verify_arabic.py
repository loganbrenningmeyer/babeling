"""Read back the Arabic beta build independently, including retained V3 data."""

import json
import sqlite3
import sys
from contextlib import closing
from pathlib import Path

from .arabic import BASE, checksum
from .publish import fixtures
from .repair_glosses import KEY


def verify(base, root):
    target = root / "definitions.sqlite"
    manifest = json.loads((root / "manifest.json").read_text())
    repairs = json.loads((root / "repairs.json").read_text())
    assert checksum(base) == BASE
    assert checksum(target) == manifest["sha256"]
    assert checksum(root / "repairs.json") == manifest["arabic_beta"]["repairs"]
    assert checksum(root / "additions.sqlite") == repairs["sha256"]
    with closing(
        sqlite3.connect(target.resolve().as_uri() + "?mode=ro", uri=True)
    ) as db:
        fixtures(db)
        db.execute("attach ? as original", (base.resolve().as_uri() + "?mode=ro",))
        for x in repairs["edits"]:
            key = tuple(
                x[k] for k in ("lang", "lemma", "pos", "gloss_lang", "source_id")
            )
            row = db.execute(
                "select senses_json from dict_entries where " + KEY, key
            ).fetchone()
            senses = (
                {s["ordinal"]: s["gloss"] for s in json.loads(row[0])} if row else {}
            )
            expected = None if x["action"] == "suppress" else x["replacement"]
            assert senses.get(x["ordinal"]) == expected, key
        # Compare original records byte-for-byte, including every previously repaired sense.
        assert (
            db.execute("""select 1 from original.dict_entries o left join main.dict_entries n
          using(lang,lemma,pos,gloss_lang,source_id) where n.spelling is not o.spelling
          or n.ipa is not o.ipa or n.senses_json is not o.senses_json limit 1""").fetchone()
            is None
        )
        assert (
            db.execute("""select 1 from original.dict_form_entries o left join main.dict_form_entries n
          using(lang,form,lemma,pos) where n.form is null or n.ipa is not o.ipa limit 1""").fetchone()
            is None
        )
        assert (
            db.execute("""select 1 from dict_entries where (lang='ar' or gloss_lang='ar')
          and (not json_valid(senses_json) or json_array_length(senses_json)=0) limit 1""").fetchone()
            is None
        )
    print("Verified Arabic edits, fixtures and original definitions and links")


if __name__ == "__main__":
    verify(*map(Path, sys.argv[1:]))
