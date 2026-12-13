"""Replay the local preview route on isolated words. No network or annotation calls."""

import json
import sys
from pathlib import Path

from api.routes.reader_dictionary import PreviewPage, reader_preview
from babeling_nlp import define


def replay(root, out, records=None):
    define.DB_PATH = root / "definitions.sqlite"
    issues = [
        json.loads(x)
        for x in (records or out / "review.jsonl").read_text().splitlines()
    ]
    keys = {
        f"v3:en:{x['source_id']}:{x['ordinal']}": x
        for x in issues
        if x["lang"] == "fr" and x["gloss_lang"] == "en"
    }
    words = sorted(
        {x["spelling"] for x in keys.values()}
        | {"redéplier", "décarafer", "flâner", "affres"}
    )
    results = []
    for word in words:
        page = PreviewPage(
            study=dict(words=[word], spaces=[""]),
            translation=dict(words=["English"], spaces=[""]),
            links={},
            groups={},
        )
        result = reader_preview(page, "fr", "en")["words"][0]
        shown = []
        if result:
            for row in result["meanings"][: result["visible"]]:
                key = row["id"].rsplit(":", 1)[0]
                shown.append([row["gloss_lang"], row["gloss"], key in keys])
        results.append(dict(word=word, visible=shown))
        print(word, [(ed, g[:38], flag) for ed, g, flag in shown])
    (out / "preview.json").write_text(json.dumps(results, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    replay(*map(Path, sys.argv[1:]))
