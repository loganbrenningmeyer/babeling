"""Read back the local candidate and replay the isolated French audit cases."""

import json
import sqlite3
import sys
from contextlib import closing
from pathlib import Path

from babeling_nlp.define import lookup_candidates

from .gloss_replay import replay
from .repair_glosses import KEY, digest
from .review_glosses import BUILD


def verify(parent, candidate, out):
    source = parent / "definitions.sqlite"
    target = candidate / "definitions.sqlite"
    decisions = out / "decisions.jsonl"
    meta = json.loads((candidate / "manifest.json").read_text())
    assert digest(source) == BUILD and digest(target) == meta["sha256"]
    assert digest(decisions) == meta["local_review"]["decisions"]
    rows = list(map(json.loads, decisions.read_text().splitlines()))
    labels = {}
    gaps = []

    def connect(path):
        return closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True))

    with connect(source) as before, connect(target) as after:
        for x in rows:
            key = tuple(
                x[k] for k in ("lang", "lemma", "pos", "gloss_lang", "source_id")
            )
            labels[key[:4]] = x["spelling"]
            result = after.execute(
                "SELECT senses_json FROM dict_entries WHERE " + KEY, key
            ).fetchone()
            actual = (
                {s["ordinal"]: s["gloss"] for s in json.loads(result[0])}
                if result
                else {}
            )
            assert actual.get(x["ordinal"]) == (
                {"suppress": None, "replace": x["replacement"]}.get(
                    x["action"], x["gloss"]
                )
            ), key
        for a, w, p, e in json.loads((candidate / "gaps.json").read_text()):
            s = labels[a, w, p, e]

            def lookup(db):
                return [
                    x["lemma"]
                    for x in lookup_candidates(db.cursor(), s, a, 10)
                    if x["gloss_lang"] == e
                ]

            gaps.append(
                dict(
                    lang=a,
                    lemma=w,
                    spelling=s,
                    pos=p,
                    gloss_lang=e,
                    before=lookup(before),
                    after=lookup(after),
                )
            )
    (out / "coverage.json").write_text(json.dumps(gaps, ensure_ascii=False, indent=2))
    replay(candidate, out, decisions)
    seen = {
        r["word"]: r["visible"] for r in json.loads((out / "preview.json").read_text())
    }
    for r in rows:
        if (
            r["lang"] == "fr"
            and r["gloss_lang"] == "en"
            and r["reason"] in ("Wrong language", "Untranslated expansion")
        ):
            assert ["en", r["replacement"], True] in seen[r["spelling"]]
    assert seen["liberté"][0][:2] == ["en", "liberty, freedom"]
    assert not seen["redéplier"] and not seen["décarafer"]
    print(
        len(rows),
        "decisions verified;",
        sum(not x["after"] for x in gaps),
        "missing same-edition lookups",
    )


if __name__ == "__main__":
    verify(*map(Path, sys.argv[1:]))
