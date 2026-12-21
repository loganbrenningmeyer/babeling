"""Read back a beta release without trusting the presence of a V3 schema alone."""

import json
import re
import sqlite3
import sys
from contextlib import closing
from pathlib import Path

from .arabic_audio import EVIDENCE, MARKS, PARENT, WORD
from .publish import fixtures
from .stage import checksum
from .verify_arabic import verify as verify_repairs


def verify(base, parent, release):
    verify_repairs(base, parent)
    target = release / "definitions.sqlite"
    report = json.loads((release / "manifest.json").read_text())
    assert checksum(target) == report.pop(
        "sha256"
    ) and target.stat().st_size == report.pop("bytes")
    assert (
        checksum(parent / "definitions.sqlite")
        == report["arabic_audio"]["parent"]
        == PARENT
    )
    assert (
        checksum(parent / "evidence/ar.sqlite")
        == report["arabic_audio"]["evidence"]
        == EVIDENCE
    )
    with closing(
        sqlite3.connect(target.resolve().as_uri() + "?mode=ro", uri=True)
    ) as db:
        assert (
            json.loads(db.execute("select data from manifest").fetchone()[0]) == report
        )
        fixtures(db)
        assert db.execute("pragma integrity_check").fetchall() == [("ok",)]
        db.execute(
            "attach ? as original",
            ((parent / "definitions.sqlite").resolve().as_uri() + "?mode=ro",),
        )
        for table in ("dict_entries", "dict_form_entries"):
            assert (
                db.execute(f"select count(*) from original.{table}").fetchone()
                == db.execute(f"select count(*) from main.{table}").fetchone()
            )
        assert not db.execute("""select 1 from original.dict_entries o left join main.dict_entries n
          using(lang,lemma,pos,gloss_lang,source_id) where n.spelling is not o.spelling
          or n.ipa is not o.ipa or n.senses_json is not o.senses_json limit 1""").fetchone()
        assert not db.execute("""select 1 from original.dict_form_entries o left join main.dict_form_entries n
          using(lang,form,lemma,pos) where n.form is null or n.ipa is not o.ipa limit 1""").fetchone()
        sources = dict(
            db.execute("select source_id,gloss_lang from dict_entries where lang='ar'")
        )
        editions = set()
        for key, uid, v, ipa, kind, ref in db.execute("select * from ar_reading"):
            assert uid in sources and ref in sources
            editions.add(sources[uid])
            assert WORD.fullmatch(v) and MARKS.sub("", v) == key and key
            assert kind in {"canonical", "inflected"}
            if ipa:
                assert kind == "canonical" and not re.search(r"[\[\]/\s]", ipa)
        assert editions == {"de", "fr", "it", "en", "es"}, editions
        for key, source, v, ipa in [
            ("ذهب", 20519, "ذَهَبَ", "ða.ha.ba"),
            ("ذهب", 20521, "ذَهَب", "ða.hab"),
            ("قطار", 26563, "قِطَار", "qi.tˤaːr"),
            ("كتب", 20695, "كُتُب", None),
        ]:
            assert db.execute(
                "select ipa from ar_reading where form=? and source_id=? and vocalized=?",
                (key, source, v),
            ).fetchone() == (ipa,)
    print(
        "Verified original repairs, all six languages, complete form index and pronunciation metadata"
    )


if __name__ == "__main__":
    verify(*map(Path, sys.argv[1:]))
